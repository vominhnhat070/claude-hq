import { useEffect, useState } from 'react';
import type { AgentState } from '../../shared/agentMachine';
import { MAX_NAME } from '../data/officeStore';
import type { AgentEvent } from '../../shared/events';
import { ROLE_INFO } from '../../shared/roles';
import { agentLog, formatTokens, topTools } from './insights';
import { STATUS_COLOR, stateText } from './Roster';

interface Props {
  agent: AgentState;
  events: AgentEvent[];
  labelOf: (agentId: string) => string;
  /** The agent's current name, and how to change it. */
  name: string;
  onRename: (name: string) => void;
  onClose: () => void;
}

const time = (ts: number) => new Date(ts).toLocaleTimeString('vi-VN', { hour12: false });

/** Everything about one agent: its name, what it is doing, what it has used, and a log of what happened to it. */
export function AgentPanel({ agent, events, labelOf, name, onRename, onClose }: Props) {
  const info = ROLE_INFO[agent.role];
  const tools = topTools(agent.toolCounts, 8);
  const maxCount = tools[0]?.count ?? 1;
  const log = agentLog(events, agent.id, labelOf);
  // Typing is kept here and saved when the box loses focus or Enter is pressed.
  const [draft, setDraft] = useState(name);
  useEffect(() => setDraft(name), [name, agent.id]);
  const save = () => {
    if (draft.trim() !== name) onRename(draft);
  };

  return (
    <div className="agent-panel">
      <div className="who">
        <div>
          <div className="role">{name || info.label}</div>
          <div className="muted">{info.label}</div>
          <div className="status" style={{ color: STATUS_COLOR[agent.status] }}>{stateText(agent)}</div>
        </div>
        <button type="button" className="ghost" onClick={onClose}>Bỏ chọn</button>
      </div>

      <label className="rename">
        <span>Tên của agent</span>
        <input
          name="agentName"
          value={draft}
          maxLength={MAX_NAME}
          placeholder="Đặt tên cho agent"
          onChange={(e) => setDraft(e.target.value)}
          onBlur={save}
          onKeyDown={(e) => {
            if (e.key === 'Enter') (e.target as HTMLInputElement).blur();
          }}
        />
      </label>

      <dl className="facts">
        <div><dt>Nhiệm vụ</dt><dd>{agent.task ?? 'chưa có'}</dd></div>
        <div><dt>Skill đang dùng</dt><dd>{agent.currentSkill ?? 'không'}</dd></div>
        <div><dt>Skill của vai trò</dt><dd>{info.skills.join(', ')}</dd></div>
      </dl>

      <div className="numbers">
        <div><b>{agent.tasksCompleted}</b><span>việc xong</span></div>
        <div className={agent.errorCount > 0 ? 'bad' : ''}><b>{agent.errorCount}</b><span>lỗi</span></div>
        <div><b>{formatTokens(agent.inputTokens)}</b><span>token vào</span></div>
        <div><b>{formatTokens(agent.outputTokens)}</b><span>token ra</span></div>
        <div><b>${agent.costUsd.toFixed(2)}</b><span>chi phí</span></div>
      </div>

      <h4>Tool đã dùng</h4>
      {tools.length === 0 ? (
        <p className="muted">Chưa dùng tool nào.</p>
      ) : (
        <ul className="bars">
          {tools.map((t) => (
            <li key={t.tool}>
              <span className="label">{t.tool}</span>
              <span className="track"><span style={{ width: `${Math.max(6, (t.count / maxCount) * 100)}%` }} /></span>
              <span className="n">{t.count}</span>
            </li>
          ))}
        </ul>
      )}

      <h4>Nhật ký</h4>
      {log.length === 0 ? (
        <p className="muted">Chưa có sự kiện nào.</p>
      ) : (
        <ol className="log" aria-label={`Nhật ký của ${info.label}`}>
          {log.map((l, i) => (
            <li key={`${l.ts}-${i}`} className={l.tone}>
              <time>{time(l.ts)}</time>
              <span>{l.text}</span>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
