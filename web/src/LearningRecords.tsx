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
        <span className="eyebrow">LEARNING / 历史</span>
        <h1 id="learning-records-title">学习记录</h1>
        <p>这里只显示当前空间的学习记录。打开历史不会继续已暂停的讨论。</p>
      </div>
    </header>
    <HistoryCenter projectId={projectId} spaceId={spaceId} onNavigate={onNavigate} onOpenRun={onOpenRun} />
    <p className="fine-print">阅读、讨论或保存练习时，续学位置会随之更新。</p>
  </section>;
}
