import { useState } from 'react';
import type { AgentState } from '../../shared/agentMachine';
import { MAX_NAME } from '../data/officeStore';
import { ROLE_INFO, ROLES, type Role } from '../../shared/roles';
import { stateText } from './Roster';

/** What each role wears, in plain words. */
const OUTFIT_VI: Record<Role, string> = {
  orchestrator: 'Vest và gậy nhạc trưởng',
  prompter: 'Mũ len tím, bóng đèn ý tưởng và sổ tay',
  coder: 'Áo hoodie, kính và laptop',
  researcher: 'Áo blouse và kính lúp',
  qa: 'Mũ thám tử và bảng kiểm',
  writer: 'Áo len, mũ bere và bút lông',
  designer: 'Tạp dề và bảng màu',
  data: 'Vest và biểu đồ',
  security: 'Đồ bảo hộ và khiên',
};

interface Props {
  agents: AgentState[];
  nameOf: (agentId: string) => string;
  onCreate: (role: Role, name: string) => void;
  onChangeRole: (agentId: string, role: Role) => void;
  onRemove: (agentId: string) => void;
}

const busy = (a: AgentState) => a.status === 'thinking' || a.status === 'tool_call' || a.status === 'waiting' || a.status === 'changing_outfit';

function RoleSelect({ value, onChange, label }: { value: Role; onChange: (r: Role) => void; label: string }) {
  return (
    <select aria-label={label} name={label} value={value} onChange={(e) => onChange(e.target.value as Role)}>
      {ROLES.map((r) => <option key={r} value={r}>{ROLE_INFO[r].label}</option>)}
    </select>
  );
}

/** Make a new agent, or send an idle one to the wardrobe to change into another role's outfit. */
export function Wardrobe({ agents, nameOf, onCreate, onChangeRole, onRemove }: Props) {
  const [newRole, setNewRole] = useState<Role>('coder');
  const [newName, setNewName] = useState('');
  const [picks, setPicks] = useState<Record<string, Role>>({});

  return (
    <div className="wardrobe">
      <section className="card">
        <h4>Tạo agent mới</h4>
        <input name="newAgentName" aria-label="Tên của agent mới" placeholder="Tên agent (bỏ trống để tự đặt)" maxLength={MAX_NAME} value={newName} onChange={(e) => setNewName(e.target.value)} />
        <div className="row">
          <RoleSelect value={newRole} onChange={setNewRole} label="Vai trò của agent mới" />
          <button
            type="button"
            onClick={() => {
              onCreate(newRole, newName);
              setNewName('');
            }}
          >
            Tạo agent
          </button>
        </div>
        <p className="outfit">👕 {OUTFIT_VI[newRole]}</p>
        <p className="muted">Skill: {ROLE_INFO[newRole].skills.join(', ')}</p>
      </section>

      <section className="card">
        <h4>Đổi trang phục</h4>
        {agents.length === 0 && <p className="muted">Chưa có agent nào. Hãy tạo một agent hoặc gửi yêu cầu.</p>}
        <ul className="swap">
          {agents.map((a) => {
            const target = picks[a.id] ?? a.role;
            const disabled = busy(a) || target === a.role;
            return (
              <li key={a.id}>
                <div className="who">
                  <b>{nameOf(a.id) || ROLE_INFO[a.role].label}</b>
                  <span className="muted">{ROLE_INFO[a.role].label} · {stateText(a)}</span>
                </div>
                <RoleSelect value={target} onChange={(r) => setPicks((p) => ({ ...p, [a.id]: r }))} label={`Trang phục mới cho ${nameOf(a.id) || ROLE_INFO[a.role].label}`} />
                <div className="acts">
                  <button type="button" disabled={disabled} onClick={() => onChangeRole(a.id, target)}>Thay đồ</button>
                  <button type="button" className="danger" disabled={busy(a)} title={busy(a) ? 'Agent đang bận, chưa xoá được' : 'Xoá agent này khỏi văn phòng'} aria-label={`Xoá ${nameOf(a.id) || ROLE_INFO[a.role].label}`} onClick={() => onRemove(a.id)}>Xoá</button>
                </div>
              </li>
            );
          })}
        </ul>
        <p className="muted">Agent chỉ đổi đồ hoặc xoá được khi đang rảnh hoặc đã xong việc. Nó sẽ ra lối ra vào, cửa tự mở, đổi trang phục rồi quay lại.</p>
      </section>

      <p className="muted">Thay đổi ở đây chỉ có trên màn hình này và mất khi tải lại trang.</p>
    </div>
  );
}
