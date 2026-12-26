// @vitest-environment jsdom
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import ReadPage from "./ReadPage";
import { getAllDocs, getPageImage } from "../apis/axios";

vi.mock("../apis/axios", () => ({ getAllDocs: vi.fn(), getPageImage: vi.fn() }));

const Where = () => <output data-testid="where">{useLocation().search}</output>;
const open = (path) => render(
  <MemoryRouter initialEntries={[path]}>
    <Routes><Route path="/read/:docId" element={<><ReadPage /><input aria-label="note" /><Where /></>} /></Routes>
  </MemoryRouter>
);

beforeEach(() => {
  let count = 0;
  URL.createObjectURL = vi.fn(() => `blob:${++count}`);
  URL.revokeObjectURL = vi.fn();
  getAllDocs.mockReset().mockResolvedValue({
    data: [{ id: 3, filename: "rag.pdf", page_count: 5 }, { id: 4, filename: "old.pdf", page_count: 0 }],
  });
  getPageImage.mockReset().mockResolvedValue(new Blob(["png"]));
});
afterEach(cleanup);

test("shows the requested page with title, count and library link", async () => {
  open("/read/3?page=2");
  expect(screen.getByText("Opening the document…")).toBeTruthy();
  expect((await screen.findByAltText("Page 2 of rag.pdf")).getAttribute("src")).toBe("blob:1");
  expect(getPageImage).toHaveBeenCalledWith(3, 2);
  expect(screen.getByRole("heading", { name: "rag.pdf" })).toBeTruthy();
  expect(screen.getByText("Page 2 of 5")).toBeTruthy();
  expect(screen.getByRole("link", { name: "Back to library" }).getAttribute("href")).toBe("/library");
});

test("moves with the buttons and stops at both ends", async () => {
  open("/read/3?page=4");
  await screen.findByAltText("Page 4 of rag.pdf");
  fireEvent.click(screen.getByRole("button", { name: "Next" }));
  await screen.findByAltText("Page 5 of rag.pdf");
  expect(screen.getByTestId("where").textContent).toBe("?page=5");
  expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:1");
  expect(screen.getByRole("button", { name: "Next" }).disabled).toBe(true);
  cleanup();
  open("/read/3");
  await screen.findByAltText("Page 1 of rag.pdf");
  expect(screen.getByRole("button", { name: "Previous" }).disabled).toBe(true);
});

test("arrow keys turn pages, but not while typing or past the ends", async () => {
  open("/read/3?page=1");
  await screen.findByAltText("Page 1 of rag.pdf");
  fireEvent.keyDown(window, { key: "ArrowLeft" });
  fireEvent.keyDown(screen.getByLabelText("note"), { key: "ArrowRight" });
  fireEvent.keyDown(document.body, { key: "ArrowRight", altKey: true });
  expect(screen.getByText("Page 1 of 5")).toBeTruthy();
  fireEvent.keyDown(document.body, { key: "ArrowRight" });
  await screen.findByAltText("Page 2 of rag.pdf");
  fireEvent.keyDown(document.body, { key: "ArrowLeft" });
  await screen.findByAltText("Page 1 of rag.pdf");
});

test.each([["abc", 1], ["0", 1], ["-3", 1], ["2.5", 1], ["", 1], ["99", 5]])("page=%s opens page %i", async (value, page) => {
  open(`/read/3?page=${value}`);
  await screen.findByAltText(`Page ${page} of rag.pdf`);
  expect(getPageImage.mock.calls).toEqual([[3, page]]);
});

test("a document that is not in the library is not found", async () => {
  open("/read/77?page=1");
  expect(await screen.findByRole("heading", { name: "Document not found" })).toBeTruthy();
  expect(getPageImage).not.toHaveBeenCalled();
});

test("a page that does not exist is reported when the page count is unknown", async () => {
  getPageImage.mockRejectedValue({ response: { status: 404 } });
  open("/read/4?page=9");
  expect(await screen.findByText("Page 9 could not be found in this document.")).toBeTruthy();
});

test("a failed page or document list can be retried", async () => {
  getPageImage.mockRejectedValueOnce(new Error("offline"));
  open("/read/3?page=2");
  expect(await screen.findByText("Page 2 could not be loaded.")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Try again" }));
  await screen.findByAltText("Page 2 of rag.pdf");
  cleanup();

  getAllDocs.mockRejectedValueOnce(new Error("offline"));
  open("/read/3?page=2");
  await screen.findByRole("heading", { name: "The document could not be opened" });
  fireEvent.click(screen.getByRole("button", { name: "Try again" }));
  await screen.findByAltText("Page 2 of rag.pdf");
});

test("a slow earlier page never replaces the current one", async () => {
  const waiting = {};
  getPageImage.mockImplementation((_, page) => new Promise((resolve) => { waiting[page] = resolve; }));
  open("/read/3?page=1");
  await screen.findByText("Loading page 1…");
  fireEvent.click(screen.getByRole("button", { name: "Next" }));
  await act(async () => waiting[2](new Blob(["two"])));
  await act(async () => waiting[1](new Blob(["one"])));
  expect(URL.createObjectURL).toHaveBeenCalledTimes(1);
  expect(screen.getByAltText("Page 2 of rag.pdf")).toBeTruthy();
});
