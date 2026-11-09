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
    <p className="fine-print">记录保留原活动、讨论和运行来源。打开历史只读查看；续学位置由主动阅读、讨论或保存练习推进。</p>
  </section>;
}
