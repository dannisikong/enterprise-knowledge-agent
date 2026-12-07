import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import App from "./App";

const mocks = vi.hoisted(() => ({
  apiFetch: vi.fn(),
  ensureSession: vi.fn(),
}));

vi.mock("./services/api", () => mocks);

const jsonResponse = (payload: unknown, ok = true) => ({
  ok,
  status: ok ? 200 : 400,
  json: async () => payload,
}) as Response;

const documentFixture = {
  id: "doc-1",
  filename: "employee-guide.txt",
  size: 128,
  status: "parsed",
  character_count: 80,
  chunk_count: 1,
  embedded_chunk_count: 0,
  embedding_status: "pending" as const,
};

const demoStatusFixture = {
  profile: "demo" as const,
  session: "valid" as const,
  checks: { database: "ok", object_storage: "ok", demo_corpus: "initialized", embedding: "not_applicable" },
  demo_corpus: { expected_count: 6, initialized_count: 6, missing_source_objects: 0 },
  documents: { total: 0, indexed: 0, pending: 0, indexing: 0, failed: 0 },
  storage_warning: "Render Free 本地文件系统为临时存储",
  recovery_guidance: { demo_corpus: "可重新初始化", user_uploads: "无法恢复", session_data: "可能丢失", embedding: "可重新建立" },
};

function setupApi(overrides: Record<string, (init?: RequestInit) => Response | Promise<Response>> = {}) {
  mocks.ensureSession.mockResolvedValue("test-session");
  mocks.apiFetch.mockImplementation(async (path: string, init?: RequestInit) => {
    if (overrides[path]) return overrides[path](init);
    if (path === "/health") return jsonResponse({ status: "ok" });
    if (path === "/documents") return jsonResponse([]);
    if (path === "/conversations") return jsonResponse(
      init?.method === "POST"
        ? { id: "conversation-1", title: "新对话", created_at: "", updated_at: "", message_count: 0 }
        : [],
    );
    if (path === "/demo/status") return jsonResponse(demoStatusFixture);
    throw new Error("Unexpected API request: " + path);
  });
}

describe("A6b frontend user flows", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    sessionStorage.clear();
    Element.prototype.scrollIntoView = vi.fn();
  });

  afterEach(() => cleanup());

  it("uploads a document, refreshes the list, and reports the parsed result", async () => {
    setupApi({
      "/documents": (init) => init?.method === "POST"
        ? jsonResponse({ filename: "employee-guide.txt", chunk_count: 1, embedding_status: "pending" })
        : jsonResponse([documentFixture]),
    });

    render(<App />);
    await screen.findByText("API 运行正常");
    fireEvent.click(screen.getByRole("button", { name: /知识库管理/ }));

    const file = new File(["员工手册内容"], "employee-guide.txt", { type: "text/plain" });
    const input = document.querySelector('input[type="file"]') as HTMLInputElement;
    fireEvent.change(input, { target: { files: [file] } });

    expect(await screen.findByText(/已完成解析与分块：employee-guide.txt/)).toBeTruthy();
    expect(await screen.findByText("employee-guide.txt")).toBeTruthy();
    expect(mocks.apiFetch).toHaveBeenCalledWith("/documents", expect.objectContaining({ method: "POST" }));
  });

  it("shows a useful upload error and allows the user to retry", async () => {
    setupApi({
      "/documents": (init) => init?.method === "POST"
        ? jsonResponse({ detail: "文件格式不受支持" }, false)
        : jsonResponse([]),
    });

    render(<App />);
    await screen.findByText("API 运行正常");
    fireEvent.click(screen.getByRole("button", { name: /知识库管理/ }));
    const file = new File(["bad"], "bad.exe", { type: "application/octet-stream" });
    fireEvent.change(document.querySelector('input[type="file"]') as HTMLInputElement, { target: { files: [file] } });

    expect(await screen.findByText("文件格式不受支持")).toBeTruthy();
    await waitFor(() => expect((document.querySelector('input[type="file"]') as HTMLInputElement).value).toBe(""));
    expect(screen.getByRole("button", { name: /选择文件，上传到知识库/ })).toBeTruthy();
  });

  it("streams an answer, renders citations, and expands the referenced evidence", async () => {
    const streamBody = new ReadableStream<Uint8Array>({
      start(controller) {
        const encoder = new TextEncoder();
        controller.enqueue(encoder.encode(
          'event: sources\ndata: {"sources":[{"id":1,"chunk_id":"chunk-1","document_id":"doc-1","filename":"employee-guide.txt","chunk_index":0,"content":"试用期为三个月。"}]}\n\n' +
          'event: token\ndata: {"content":"试用期为三个月 [1]。"}\n\n' +
          'event: done\ndata: {}\n\n',
        ));
        controller.close();
      },
    });

    setupApi({
      "/conversations": (init) => jsonResponse(
        init?.method === "POST"
          ? { id: "conversation-1", title: "新对话", created_at: "", updated_at: "", message_count: 0 }
          : [{ id: "conversation-1", title: "员工试用期", created_at: "", updated_at: "", message_count: 2 }],
      ),
      "/conversations/conversation-1/messages/stream": () => ({
        ok: true,
        status: 200,
        body: streamBody,
        json: async () => ({}),
      }) as Response,
    });

    render(<App />);
    await screen.findByText("API 运行正常");
    fireEvent.change(screen.getByPlaceholderText(/向企业知识库提问/), { target: { value: "员工试用期多长？" } });
    fireEvent.click(screen.getByRole("button", { name: /发送/ }));

    const citation = await screen.findByRole("link", { name: "[1]" });
    expect(screen.getByText(/试用期为三个月/)).toBeTruthy();
    expect(screen.queryByText("试用期为三个月。")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: /employee-guide.txt/ }));
    expect(await screen.findByText("试用期为三个月。")).toBeTruthy();
    expect(mocks.apiFetch).toHaveBeenCalledWith(
      "/conversations/conversation-1/messages/stream",
      expect.objectContaining({ method: "POST" }),
    );
  });
});
