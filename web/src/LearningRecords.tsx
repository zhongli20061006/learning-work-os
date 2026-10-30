import { HistoryCenter } from "./HistoryCenter";
import type { PageRoute } from "./navigation";

export function LearningRecords({
  projectId,
  spaceId,
  onNavigate,
  onOpenRun,
}: {
  projectId: string;
  spaceId: string;
  onNavigate: (route: PageRoute) => void;
  onOpenRun: (runId: string) => void;
}) {
  return <section className="learning-records" aria-labelledby="learning-records-title">
    <header className="learning-overview-heading">
      <div>
        <span className="eyebrow">LEARNING / 真实来源</span>
        <h1 id="learning-records-title">学习记录</h1>
        <p>按当前 Project 与 Space 在服务端分页前筛选；记录只在存在真实来源时显示。</p>
      </div>
    </header>
    <HistoryCenter projectId={projectId} spaceId={spaceId} onNavigate={onNavigate} onOpenRun={onOpenRun} />
    <p className="fine-print">此处显示已实现的会话、Task、Run 与成果投影。完整练习证据聚合、服务端续学和后台摘要仍由后续批次负责，不在此伪造。</p>
  </section>;
}
