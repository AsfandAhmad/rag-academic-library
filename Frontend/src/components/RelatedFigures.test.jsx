// @vitest-environment jsdom
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import RelatedFigures from "./RelatedFigures";
import { getImageBlob } from "../apis/axios";

vi.mock("../apis/axios", () => ({ getImageBlob: vi.fn() }));

const figure = {
  id: 7, doc_id: 3, filename: "rag.pdf", page: 9, caption: "Figure 1: RAG workflow", url: "/figures/7/image", score: 0.98,
};
const show = (figures) => render(<MemoryRouter><RelatedFigures figures={figures} /></MemoryRouter>);

beforeEach(() => {
  let count = 0;
  URL.createObjectURL = vi.fn(() => `blob:${++count}`);
  URL.revokeObjectURL = vi.fn();
  getImageBlob.mockReset().mockResolvedValue(new Blob(["png"]));
});
afterEach(cleanup);

test("renders nothing without figures", () => {
  expect(show([]).container.innerHTML).toBe("");
  expect(show(undefined).container.innerHTML).toBe("");
  expect(getImageBlob).not.toHaveBeenCalled();
});

test("shows the image, caption and source, and links to the source page", async () => {
  show([figure]);
  expect(screen.getByRole("heading", { name: "Related figures" })).toBeTruthy();
  expect(screen.getByText("Loading figure…")).toBeTruthy();
  const image = await screen.findByAltText("Figure 1: RAG workflow");
  expect(image.getAttribute("src")).toBe("blob:1");
  expect(getImageBlob).toHaveBeenCalledWith("/figures/7/image");
  expect(screen.getByText("Figure 1: RAG workflow")).toBeTruthy();
  expect(screen.getByText("rag.pdf, page 9")).toBeTruthy();
  expect(screen.getByRole("link").getAttribute("href")).toBe("/read/3?page=9");
});

test("a figure without a caption still has alt text", async () => {
  show([{ ...figure, caption: "" }]);
  expect(await screen.findByAltText("Figure without a caption from rag.pdf")).toBeTruthy();
});

test("a failed download or a broken image shows a message and keeps the link", async () => {
  getImageBlob.mockRejectedValueOnce(new Error("offline"));
  show([figure, { ...figure, id: 8, url: "/figures/8/image", caption: "Second" }]);
  expect(await screen.findByText("This figure could not be loaded.")).toBeTruthy();
  fireEvent.error(await screen.findByAltText("Second"));
  expect(screen.getAllByText("This figure could not be loaded.")).toHaveLength(2);
  expect(screen.getAllByRole("link")).toHaveLength(2);
});

test("releases object URLs", async () => {
  const { unmount } = show([figure]);
  await screen.findByAltText(figure.caption);
  unmount();
  await waitFor(() => expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:1"));
});
