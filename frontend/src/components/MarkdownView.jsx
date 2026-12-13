import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";

export default function MarkdownView({ content, className = "" }) {
  if (!content) return null;
  return (
    <div className={`markdown ${className}`}>
      <Markdown remarkPlugins={[remarkGfm]}>{content}</Markdown>
    </div>
  );
}
