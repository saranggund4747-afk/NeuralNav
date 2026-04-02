import NeuralNavLogo from "./NeuralNavLogo.jsx";
import { getNeo4jBrowserUrl } from "../utils/neoBrowserUrl.js";

export default function WorkspaceHeader() {
  return (
    <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
      <div>
        <div className="flex flex-row items-center gap-2.5 pt-1">
          <NeuralNavLogo size={34} />
          <p className="m-0 text-[1.26rem] font-extrabold leading-tight tracking-tight text-nn-text">NeuralNav</p>
        </div>
        <p className="mb-0 mt-1.5 max-w-md text-[0.95rem] font-medium leading-snug text-nn-muted">
          <span className="font-bold text-[#ea580c]">Code questions.</span> Graph-powered answers.
        </p>
      </div>
      <div className="flex shrink-0 flex-wrap items-center justify-end gap-2 sm:pt-2.5">
        <a
          href={getNeo4jBrowserUrl()}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center justify-center rounded-[10px] border border-[#c2410c] bg-[#ea580c] px-[1rem] py-[0.55rem] text-[0.8125rem] font-semibold text-white shadow-[0_1px_3px_rgba(234,88,12,0.35)] transition hover:border-[#9a3412] hover:bg-[#c2410c]"
        >
          Open Neo4j
        </a>
      </div>
    </div>
  );
}
