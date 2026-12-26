// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { getResearchOptions, getResearchSettings, saveResearchSettings } from "../apis/axios";
import ResearchSettings from "./ResearchSettings";

vi.mock("../apis/axios", () => ({
  getResearchSettings: vi.fn(),
  getResearchOptions: vi.fn(),
  saveResearchSettings: vi.fn(),
}));

const defaults = {
  doc_ids: [], subjects: [], topic: "", conditions: "", strictness: "balanced", answer_length: "medium",
};
const options = {
  documents: [
    { id: 1, filename: "rag.pdf", category: "AI" },
    { id: 2, filename: "nile.pdf", category: "History" },
  ],
  subjects: ["AI", "History"],
};

const open = async () => {
  render(<MemoryRouter><ResearchSettings /></MemoryRouter>);
  await screen.findByRole("button", { name: "Save research settings" });
};

beforeEach(() => {
  vi.resetAllMocks();
  getResearchSettings.mockResolvedValue({ data: defaults });
  getResearchOptions.mockResolvedValue({ data: options });
  saveResearchSettings.mockImplementation(async (data) => ({ data }));
});
afterEach(cleanup);

describe("ResearchSettings", () => {
  it("shows a loading message, then the saved choices", async () => {
    getResearchSettings.mockResolvedValue({
      data: { ...defaults, doc_ids: [2], topic: "Egypt", strictness: "strict", answer_length: "long" },
    });
    render(<MemoryRouter><ResearchSettings /></MemoryRouter>);
    expect(screen.getByRole("status").textContent).toMatch(/loading/i);
    expect((await screen.findByRole("checkbox", { name: "nile.pdf" })).checked).toBe(true);
    expect(screen.getByRole("checkbox", { name: "rag.pdf" }).checked).toBe(false);
    expect(screen.getByLabelText(/research topic/i).value).toBe("Egypt");
    expect(screen.getByRole("radio", { name: /strict/i }).checked).toBe(true);
    expect(screen.getByRole("radio", { name: /long/i }).checked).toBe(true);
    expect(screen.queryByText(/unsaved changes/i)).toBeNull();
  });

  it("saves every choice and confirms", async () => {
    await open();
    fireEvent.click(screen.getByRole("checkbox", { name: "rag.pdf" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "AI" }));
    fireEvent.change(screen.getByLabelText(/research topic/i), { target: { value: "Retrieval" } });
    fireEvent.change(screen.getByLabelText(/extra conditions/i), { target: { value: "Simple English" } });
    fireEvent.click(screen.getByRole("radio", { name: /relaxed/i }));
    fireEvent.click(screen.getByRole("radio", { name: /short/i }));
    expect(screen.getByText(/unsaved changes/i)).toBeTruthy();
    expect(screen.getByText(/1 of 2 documents/)).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Save research settings" }));
    await screen.findByText(/^Saved\./);
    expect(saveResearchSettings).toHaveBeenCalledWith({
      doc_ids: [1], subjects: ["AI"], topic: "Retrieval", conditions: "Simple English",
      strictness: "relaxed", answer_length: "short",
    });
    expect(screen.queryByText(/unsaved changes/i)).toBeNull();
  });

  it("drops the unsaved hint when a change is undone", async () => {
    await open();
    const box = screen.getByRole("checkbox", { name: "rag.pdf" });
    fireEvent.click(box);
    fireEvent.click(box);
    expect(screen.queryByText(/unsaved changes/i)).toBeNull();
  });

  it("shows the server's sentence and keeps the edits when saving fails", async () => {
    saveResearchSettings.mockRejectedValue({ response: { data: { detail: "The topic is not allowed." } } });
    await open();
    fireEvent.change(screen.getByLabelText(/research topic/i), { target: { value: "x" } });
    fireEvent.click(screen.getByRole("button", { name: "Save research settings" }));
    await waitFor(() => expect(screen.getByRole("alert").textContent).toBe("The topic is not allowed."));
    expect(screen.getByLabelText(/research topic/i).value).toBe("x");
  });

  it("shows a plain sentence when the server is unreachable", async () => {
    saveResearchSettings.mockRejectedValue(new Error("Network Error"));
    await open();
    fireEvent.click(screen.getByRole("button", { name: "Save research settings" }));
    await waitFor(() => expect(screen.getByRole("alert").textContent).toMatch(/were not saved/i));
  });

  it("links to upload when there are no documents", async () => {
    getResearchOptions.mockResolvedValue({ data: { documents: [], subjects: [] } });
    render(<MemoryRouter><ResearchSettings /></MemoryRouter>);
    expect((await screen.findByRole("link", { name: /upload/i })).getAttribute("href")).toBe("/upload");
  });

  it("offers a retry when loading fails", async () => {
    getResearchSettings.mockRejectedValueOnce(new Error("down"));
    render(<MemoryRouter><ResearchSettings /></MemoryRouter>);
    fireEvent.click(await screen.findByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("checkbox", { name: "rag.pdf" })).toBeTruthy();
  });

  it("warns when documents and subjects do not overlap", async () => {
    await open();
    fireEvent.click(screen.getByRole("checkbox", { name: "rag.pdf" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "History" }));
    expect(screen.getByText(/no document matches both/i)).toBeTruthy();
  });

  it("says so when a saved document was deleted, and does not send its id", async () => {
    getResearchSettings.mockResolvedValue({ data: { ...defaults, doc_ids: [1, 99] } });
    await open();
    expect(screen.getByText(/no longer in your library/i)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Save research settings" }));
    await screen.findByText(/^Saved\./);
    expect(saveResearchSettings.mock.calls[0][0].doc_ids).toEqual([1]);
    expect(screen.queryByText(/no longer in your library/i)).toBeNull();
  });

  it("groups and labels every control", async () => {
    await open();
    for (const name of ["Documents", "Subjects", "Strictness", "Answer length"]) {
      expect(screen.getByRole("group", { name })).toBeTruthy();
    }
    expect(screen.getByLabelText(/research topic/i).maxLength).toBe(200);
    expect(screen.getByLabelText(/extra conditions/i).maxLength).toBe(1000);
    expect(screen.getByLabelText(/extra conditions/i)).toHaveAccessibleDescription(/only when an AI writer is connected; direct quotes .* ignore this/i);
  });
});
