import { Send } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import MinionRobotIcon from "./MinionRobotIcon.jsx";

function AssistantAvatar() {
  return (
    <div
      className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-[#e8e4dc] bg-white shadow-sm"
      aria-hidden
    >
      <MinionRobotIcon size={26} className="drop-shadow-sm" />
    </div>
  );
}

/** Markdown overrides — light card, same palette as user/query area. */
const markdownComponents = {
  table: ({ children }) => (
    <div className="my-3 overflow-x-auto rounded-lg border border-[#e5e7eb] bg-white">
      <table className="w-full border-collapse border border-[#e5e7eb] text-left text-sm text-nn-text">
        {children}
      </table>
    </div>
  ),
  thead: ({ children }) => <thead className="bg-[#f4f4f5]">{children}</thead>,
  tbody: ({ children }) => (
    <tbody className="[&_tr:nth-child(even)]:bg-[#fafafa] [&_tr:nth-child(odd)]:bg-white">{children}</tbody>
  ),
  tr: ({ children }) => <tr className="border-b border-[#e5e7eb]">{children}</tr>,
  th: ({ children }) => (
    <th className="border border-[#e5e7eb] px-3 py-2 text-xs font-semibold uppercase tracking-wide text-nn-text">
      {children}
    </th>
  ),
  td: ({ children }) => (
    <td className="border border-[#e5e7eb] px-3 py-2 align-top text-nn-muted">{children}</td>
  ),
  pre: ({ children }) => (
    <pre className="my-3 overflow-x-auto rounded-lg border border-[#e5e7eb] bg-white p-3 text-sm leading-relaxed text-nn-text shadow-inner">
      {children}
    </pre>
  ),
  code: ({ inline, className, children, ...props }) => {
    if (inline) {
      return (
        <code
          className="rounded bg-[#f4f4f5] px-1.5 py-0.5 font-mono text-[0.875em] text-nn-text"
          {...props}
        >
          {children}
        </code>
      );
    }
    return (
      <code className={`font-mono text-sm text-nn-text ${className || ""}`} {...props}>
        {children}
      </code>
    );
  },
  ol: ({ children }) => (
    <ol className="my-2 list-decimal space-y-1 pl-5 marker:font-medium marker:text-nn-muted">{children}</ol>
  ),
  ul: ({ children }) => (
    <ul className="my-2 list-outside list-disc space-y-1 pl-5 marker:text-nn-muted">{children}</ul>
  ),
  li: ({ children }) => (
    <li className="leading-relaxed text-nn-text [&>p]:mb-0 [&>p]:inline [&>p:first-child]:inline">
      {children}
    </li>
  ),
  p: ({ children }) => <p className="mb-2 last:mb-0 leading-relaxed text-nn-text">{children}</p>,
  strong: ({ children }) => <strong className="font-semibold text-nn-text">{children}</strong>,
  a: ({ href, children }) => (
    <a
      href={href}
      className="font-medium text-[#e85a1a] underline-offset-2 hover:underline"
      target="_blank"
      rel="noreferrer noopener"
    >
      {children}
    </a>
  ),
  blockquote: ({ children }) => (
    <blockquote className="my-2 border-l-4 border-[#F0C97A] pl-3 italic text-nn-muted">{children}</blockquote>
  ),
  hr: () => <hr className="my-4 border-[#e5e7eb]" />,
};

/**
 * Last 2 turns only: max 4 messages (user + assistant), excluding the message being sent.
 * Caller must pass `messages` before appending the new user turn.
 */
function buildChatHistoryForApi(messages) {
  const MAX_HISTORY_MESSAGES = 4;
  return messages
    .filter(
      (m) =>
        (m.role === "user" || m.role === "assistant") &&
        !m.isError &&
        typeof m.content === "string",
    )
    .slice(-MAX_HISTORY_MESSAGES)
    .map((m) => ({ role: m.role, content: m.content }));
}

/**
 * @param {{
 *   activeAppId: string | null,
 *   onSend: (payload: {
 *     question: string,
 *     history: { role: 'user' | 'assistant', content: string }[],
 *   }) => Promise<{ role: 'assistant', content: string }>,
 * }} props
 */
export default function ChatInterface({ activeAppId, onSend }) {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState(null);
  const bottomRef = useRef(null);

  const remarkPlugins = useMemo(() => [remarkGfm], []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  function buildQuestionForApi(raw) {
    return raw.trim();
  }

  function buildUserDisplay(raw) {
    return raw.trim();
  }

  async function handleSubmit(e) {
    e.preventDefault();
    const raw = input.trim();
    if (!raw || !activeAppId || sending) return;
    setError(null);
    setInput("");
    const display = buildUserDisplay(raw);
    const history = buildChatHistoryForApi(messages);
    setMessages((m) => [...m, { role: "user", content: display }]);
    setSending(true);
    try {
      const reply = await onSend({
        question: buildQuestionForApi(raw),
        history,
      });
      setMessages((m) => [...m, reply]);
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      setError(msg);
      setMessages((m) => [
        ...m,
        { role: "assistant", content: `**Error:** ${msg}`, isError: true },
      ]);
    } finally {
      setSending(false);
    }
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col rounded-2xl border border-[#e8e4dc] bg-white shadow-[0_4px_24px_rgba(15,23,42,0.05)]">
      <div className="border-b border-[#f0ebe3] p-5 pb-4">
        <div className="flex items-center gap-2.5">
          <MinionRobotIcon size={28} className="drop-shadow-sm" />
          <p className="m-0 text-base font-bold tracking-tight text-nn-text">Minion</p>
        </div>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4">
        {!activeAppId ? (
          <p className="text-sm text-nn-muted">Select a workspace to run queries over its indexed repos.</p>
        ) : messages.length === 0 ? (
          <div className="rounded-[10px] border border-[#e5e7eb] bg-[#fafafa] px-4 py-3 text-sm text-nn-muted">
            I&apos;m <strong className="text-nn-text">Minion</strong>. Ask a question about your indexed codebase
            below.
          </div>
        ) : (
          <ul className="m-0 list-none p-0">
            {messages.map((msg, i) => {
              const prev = i > 0 ? messages[i - 1] : null;
              const assistantTopGap =
                msg.role !== "user"
                  ? i > 0 && prev?.role === "user"
                    ? "mt-10 pt-1"
                    : i > 0
                      ? "mt-6"
                      : ""
                  : "";
              const userTopGap =
                msg.role === "user" && i > 0 && prev?.role === "assistant" ? "mt-10 pt-1" : "";

              return msg.role === "user" ? (
                <li
                  key={`${i}-${msg.role}`}
                  className={`flex w-full min-w-0 justify-end pb-1 ${userTopGap}`}
                >
                  <div className="min-w-0 w-fit max-w-[min(100%,42rem)] rounded-[10px] border border-[#e5e7eb] bg-[#fafafa] px-4 py-3 text-sm text-nn-text">
                    <p className="m-0 whitespace-pre-wrap font-sans">{msg.content}</p>
                  </div>
                </li>
              ) : (
                <li key={`${i}-${msg.role}`} className={`w-full min-w-0 ${assistantTopGap}`}>
                  <div className="mx-auto flex w-full min-w-0 max-w-[min(100%,42rem)] flex-col items-start gap-2">
                    <AssistantAvatar />
                    <div
                      className={`min-w-0 w-full rounded-[10px] border px-4 py-3 text-sm ${
                        msg.isError
                          ? "border-red-200 bg-red-50 text-red-800"
                          : "border-[#e5e7eb] bg-[#fafafa] text-nn-text"
                      }`}
                    >
                      <div
                        className={
                          msg.isError
                            ? "prose prose-sm md:prose-base max-w-none text-red-900 prose-p:mb-2 prose-strong:font-semibold"
                            : [
                                "prose prose-sm md:prose-base max-w-none text-nn-text",
                                "prose-headings:scroll-mt-4 prose-headings:font-semibold prose-headings:text-nn-text",
                                "prose-p:text-nn-text prose-li:text-nn-text",
                                "[&_li>ul]:ml-5 [&_li>ul]:mt-1 [&_li>ol]:ml-5 [&_li>ol]:mt-1",
                                "[&_ul]:pl-5 [&_ol]:pl-5",
                              ].join(" ")
                        }
                      >
                        <ReactMarkdown remarkPlugins={remarkPlugins} components={markdownComponents}>
                          {msg.content}
                        </ReactMarkdown>
                      </div>
                    </div>
                  </div>
                </li>
              );
            })}
            {sending ? (
              <li className="mt-10 w-full min-w-0 pt-1">
                <div className="mx-auto flex w-full min-w-0 max-w-[min(100%,42rem)] flex-col items-start gap-2">
                  <AssistantAvatar />
                  <span className="text-xs text-nn-muted-light">Thinking…</span>
                </div>
              </li>
            ) : null}
          </ul>
        )}
        <div ref={bottomRef} />
      </div>

      {error && messages.length === 0 ? (
        <p className="border-t border-[#f0ebe3] px-5 py-2 text-xs text-red-600">{error}</p>
      ) : null}

      <form
        onSubmit={handleSubmit}
        className="shrink-0 border-t border-[#f0ebe3] bg-white/95 p-4 backdrop-blur"
      >
        <div className="flex max-w-4xl gap-2">
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                handleSubmit(e);
              }
            }}
            disabled={!activeAppId || sending}
            rows={2}
            placeholder="Ask a question about your codebase…"
            className="min-h-[44px] flex-1 resize-y rounded-[11px] border-[1.5px] border-[#e8e4dc] bg-white px-3 py-2 text-sm text-nn-text placeholder:text-nn-muted-light outline-none focus:border-[#F0C97A] disabled:opacity-50"
          />
          <button
            type="submit"
            disabled={!activeAppId || sending || !input.trim()}
            className="self-end rounded-[11px] border-[1.5px] border-[#e85a1a] bg-gradient-to-b from-[#FF6B24] to-[#e85a1a] p-2.5 text-white shadow-[0_2px_8px_rgba(234,88,12,0.22)] transition hover:brightness-105 disabled:cursor-not-allowed disabled:opacity-40"
            aria-label="Send"
          >
            <Send className="h-4 w-4" />
          </button>
        </div>
      </form>
    </div>
  );
}
