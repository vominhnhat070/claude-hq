import { useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore } from 'react';
import { DEFAULT_REPAIR_SKILL, REPAIR_LIMITS } from '../shared/repair';
import { buildResumePrompt, interruptedRun } from '../shared/resume';
import { ROLE_INFO, ROLES, type Role } from '../shared/roles';
import { answerPermission, composePrompt, connectBridge, interrupt, loadConfig, resetOffice, sendPrompt, setMode, uploadFile } from './data/bridge';
import { OfficeStore } from './data/officeStore';
import { Stage, type TimeMode } from './scene/Stage';
import { AgentPanel } from './ui/AgentPanel';
import { Clearance } from './ui/Clearance';
import { CodeScreen } from './ui/CodeScreen';
import { PromptDesk } from './ui/PromptDesk';
import { Roster } from './ui/Roster';
import { StatsBoard } from './ui/StatsBoard';
import { Ticker } from './ui/Ticker';
import { formatTokens } from './ui/insights';
import { Wardrobe } from './ui/Wardrobe';

/** The right-hand sheet shows one of six things at a time. */
type Sheet = 'closed' | 'preview' | 'stats' | 'wardrobe' | 'prompt' | 'agent' | 'code';

const TIME_MODES: TimeMode[] = ['day', 'night', 'auto'];
const TIME_LABEL: Record<TimeMode, string> = { day: '☀ Ngày', night: '☾ Đêm', auto: '◐ Tự động' };

/** The saved day/night choice; storage can be blocked, so every access is guarded. */
function savedTimeMode(): TimeMode {
  try {
    const v = localStorage.getItem('hq-time-mode');
    return v === 'night' || v === 'auto' ? v : 'day';
  } catch {
    return 'day';
  }
}

export function App() {
  const store = useMemo(() => new OfficeStore(), []);
  const cfg = useMemo(loadConfig, []);
  useSyncExternalStore(
    (cb) => store.subscribe(cb),
    () => store.version,
  );

  const [connected, setConnected] = useState(false);
  const [role, setRole] = useState<Role | 'auto'>('auto');
  const [skill, setSkill] = useState('');
  const [prompt, setPrompt] = useState('');
  const [cwd, setCwd] = useState('');
  /** Let the prompt agent rewrite the request in detail before the orchestrator gets it. */
  const [refine, setRefine] = useState(true);
  // "Auto-approve": agents never wait for Allow/Deny. On by default, remembered in this browser.
  const [autoAllow, setAutoAllow] = useState(() => {
    try {
      return localStorage.getItem('hq-auto-allow') !== '0';
    } catch {
      return true;
    }
  });
  const changeAutoAllow = (on: boolean) => {
    setAutoAllow(on);
    try {
      localStorage.setItem('hq-auto-allow', on ? '1' : '0');
    } catch {
      /* storage blocked: the choice just is not remembered */
    }
  };
  /** The rewritten prompt whose card the user closed. */
  const [hideRefined, setHideRefined] = useState('');
  const [error, setError] = useState('');
  /** True while the agents are walking back to their desks before a task starts. */
  const [gathering, setGathering] = useState(false);
  const skipRef = useRef<(() => void) | null>(null);
  const [sheet, setSheet] = useState<Sheet>('closed');
  const [previewKey, setPreviewKey] = useState(0);
  const [previewFile, setPreviewFile] = useState('index.html');
  const wasRunning = useRef(false);
  const frameRef = useRef<HTMLIFrameElement | null>(null);
  // Direct edit: pick an element in the preview, say how its look or effect should change, the Repair agent edits the source.
  const [picking, setPicking] = useState(false);
  const [picked, setPicked] = useState<{ selector: string; html: string } | null>(null);
  const [editText, setEditText] = useState('');
  const [editSkill, setEditSkill] = useState('');
  const stageRef = useRef<Stage | null>(null);
  const [timeMode, setTimeMode] = useState<TimeMode>(savedTimeMode);
  const timeModeRef = useRef(timeMode);
  timeModeRef.current = timeMode;

  useEffect(() => {
    const stage = new Stage();
    stage.setTimeMode(timeModeRef.current);
    stageRef.current = stage;
    // Canvas text needs the web fonts; wait briefly, but never block when offline.
    const fontsReady = Promise.race([document.fonts.ready, new Promise((r) => setTimeout(r, 2500))]);
    void fontsReady.then(() => stage.mount(document.getElementById('stage') as HTMLElement, store));
    const off = connectBridge(store, cfg, setConnected);
    return () => {
      off();
      stage.destroy();
    };
  }, [store, cfg]);

  const status = store.status;
  const live = status?.mode === 'live';
  const running = status?.running ?? false;
  const agents = Object.values(store.world.agents).sort((a, b) => a.id.localeCompare(b.id));
  const ask = store.prompts[0];
  const selected = store.selectedId ? store.world.agents[store.selectedId] : undefined;
  const skills = role === 'auto' ? [] : ROLE_INFO[role].skills;
  // The last task sent from this page, kept so a stopped run can be continued.
  const lastTask = useRef<{ text: string; cwd: string | undefined } | null>(null);
  const canResume = live && !running && !gathering && lastTask.current !== null && interruptedRun(store.events);
  const nameOf = (id: string) => store.nameOf(id);
  const labelOf = (id: string) => {
    const a = store.world.agents[id];
    return a ? (nameOf(id) || ROLE_INFO[a.role].label).toUpperCase() : id;
  };
  const previewUrl = `${cfg.baseUrl}/p/${encodeURIComponent(cfg.token)}/${previewFile
    .replace(/^\/+/, '')
    .split('/')
    .map(encodeURIComponent)
    .join('/')}`;

  // Picking an agent (in the office or the roster) opens its tab; clearing the pick closes that tab.
  useEffect(() => {
    // The prompt agent opens its workspace (its details stay one tab away); everyone else opens their details.
    if (store.selectedId) setSheet(store.world.agents[store.selectedId]?.role === 'prompter' ? 'prompt' : 'agent');
    else setSheet((s) => (s === 'agent' ? 'closed' : s));
  }, [store.selectedId]);

  // Reload the preview each time Claude finishes a run, so new files show up.
  useEffect(() => {
    if (wasRunning.current && !running) setPreviewKey((k) => k + 1);
    // A run just started: open the live code screen so the work can be watched (a sheet the user already opened stays).
    if (!wasRunning.current && running && live) setSheet((s) => (s === 'closed' ? 'code' : s));
    wasRunning.current = running;
  }, [running]);

  const tellFrame = useCallback((on: boolean) => frameRef.current?.contentWindow?.postMessage({ type: 'hq-pick', on }, '*'), []);

  // The previewed page reports the element the user clicked. Only messages from our own iframe count.
  useEffect(() => {
    const onMessage = (e: MessageEvent) => {
      const d = e.data as { type?: string; selector?: unknown; html?: unknown } | null;
      if (!d || d.type !== 'hq-picked' || e.source !== frameRef.current?.contentWindow) return;
      if (typeof d.selector !== 'string' || typeof d.html !== 'string') return;
      setPicked({ selector: d.selector.slice(0, REPAIR_LIMITS.selector), html: d.html.slice(0, REPAIR_LIMITS.html) });
      setPicking(false);
      tellFrame(false);
    };
    window.addEventListener('message', onMessage);
    return () => window.removeEventListener('message', onMessage);
  }, [tellFrame]);

  // A reloaded preview forgets pick mode; keep the button honest.
  useEffect(() => setPicking(false), [previewKey, previewFile]);

  // Make room for the sheet: shrink the office canvas and let Pixi re-fit it.
  const open = sheet !== 'closed';
  useEffect(() => {
    const wide = window.innerWidth >= 900;
    const stage = document.getElementById('stage');
    if (stage) stage.style.right = open && wide ? 'min(46vw, 760px)' : '0';
    document.body.classList.toggle('has-preview', open && wide);
    window.dispatchEvent(new Event('resize'));
  }, [open]);

  const cycleTime = () => {
    const next = TIME_MODES[(TIME_MODES.indexOf(timeMode) + 1) % TIME_MODES.length] ?? 'day';
    setTimeMode(next);
    stageRef.current?.setTimeMode(next);
    try {
      localStorage.setItem('hq-time-mode', next);
    } catch {
      /* the choice just is not remembered */
    }
  };

  /** Wardrobe changes are local to this screen: they are events applied to the store, not sent to Claude. */
  const createAgent = (r: Role, name: string) => {
    let n = 1;
    while (store.world.agents[`custom-${n}`]) n++;
    const id = `custom-${n}`;
    store.apply({ kind: 'agent', event: { type: 'agent_registered', ts: Date.now(), agentId: id, role: r } });
    if (name.trim()) store.setName(id, name);
  };
  const changeRole = (agentId: string, r: Role) => {
    store.apply({ kind: 'agent', event: { type: 'role_changed', ts: Date.now(), agentId, role: r } });
  };

  const removeAgent = (agentId: string) => store.removeAgent(agentId);

  /** Back to an empty office: no agents, no log, no token count, and the next task starts a fresh conversation. */
  const resetAll = async () => {
    if (running || gathering) return;
    if (!window.confirm('Làm mới văn phòng?\n\nTất cả agent, nhật ký, token và chi phí sẽ bị xoá. Code trong thư mục dự án của bạn không bị ảnh hưởng.')) return;
    setError('');
    const r = await resetOffice(cfg);
    if (!r.ok) setError(r.error ?? 'Không làm mới được');
  };

  const toggle = (target: 'preview' | 'stats' | 'wardrobe' | 'prompt' | 'code') => setSheet((s) => (s === target ? 'closed' : target));
  const closeSheet = () => {
    if (store.selectedId) store.select(null);
    setSheet('closed');
  };

  /** Waits until every agent is back at its desk. The Skip button (skipRef) puts them there at once instead. */
  const gatherAgents = (stage: Stage) =>
    new Promise<void>((resolve) => {
      let done = false;
      const finish = () => {
        if (done) return;
        done = true;
        clearInterval(timer);
        clearTimeout(limit);
        skipRef.current = null;
        stage.endGather();
        setGathering(false);
        resolve();
      };
      const timer = setInterval(() => {
        if (stage.isGathered()) finish();
      }, 150);
      const limit = setTimeout(finish, 30_000); // never wait forever
      skipRef.current = () => {
        stage.snapToDesks();
        finish();
      };
      stage.startGather();
      setGathering(true);
    });

  /** Starts a task: the agents go back to their desks first, then the request goes to the bridge. `refineIt` lets the prompt agent rewrite it. */
  const dispatch = async (text: string, refineIt: boolean, files: string[] = []): Promise<boolean> => {
    setError('');
    // The agents already in the office (live or demo) go back to their desks first; Skip puts them there at once.
    const stage = stageRef.current;
    if (stage && Object.keys(store.world.agents).length > 0) await gatherAgents(stage);
    const r = await sendPrompt(cfg, { prompt: text, skill: skill || undefined, cwd: live && cwd ? cwd : undefined, refine: refineIt, autoAllow, ...(files.length > 0 ? { files } : {}) });
    if (!r.ok) setError(r.error ?? 'Không gửi được');
    else lastTask.current = { text, cwd: live && cwd ? cwd : undefined };
    return r.ok;
  };

  /** The run was stopped before it finished: continue from the files already on disk instead of starting over. */
  const resume = async () => {
    const t = lastTask.current;
    if (!t || gathering || running) return;
    setError('');
    const r = await sendPrompt(cfg, { prompt: buildResumePrompt(t.text), cwd: t.cwd, refine: false, autoAllow });
    if (!r.ok) setError(r.error ?? 'Không làm tiếp được');
  };

  const send = async () => {
    const text = prompt.trim() || (live ? '' : 'demo');
    if (!text || gathering) return;
    if (await dispatch(text, refine)) setPrompt('');
  };

  /** One round in the prompt workspace: only the prompt agent works, the orchestrator does not start. */
  const compose = async (p: { idea: string; current: string; feedback: string; files: string[] }): Promise<boolean> => {
    setError('');
    const r = await composePrompt(cfg, { idea: p.idea, current: p.current || undefined, feedback: p.feedback || undefined, files: p.files.length > 0 ? p.files : undefined, cwd: live && cwd ? cwd : undefined });
    if (!r.ok) setError(r.error ?? 'Không soạn được prompt');
    return r.ok;
  };

  /** Switches between the free demo and the real Claude Code. Going live asks first, because it uses the account and costs money. */
  const switchMode = async () => {
    if (!status || running) return;
    const next = live ? 'demo' : 'live';
    if (next === 'live' && !window.confirm('Chuyển sang LIVE?\n\nClaude Code thật sẽ chạy bằng tài khoản của bạn và có thể tốn phí. Nếu ô "⚡ Tự duyệt" đang bật, agent ghi file và chạy lệnh mà không hỏi bạn.')) return;
    const r = await setMode(cfg, next);
    if (!r.ok) setError(r.error ?? 'Không đổi được chế độ');
  };

  const togglePick = () => {
    const next = !picking;
    setPicking(next);
    tellFrame(next);
  };

  /** Direct edit: the request is already precise, so it goes straight to the Repair agent (no prompt agent, no gathering). */
  const sendEdit = async () => {
    const text = editText.trim();
    if (!picked || !text) return;
    setError('');
    const r = await sendPrompt(cfg, {
      prompt: text,
      skill: editSkill || undefined,
      cwd: cwd || undefined,
      refine: false,
      autoAllow,
      repair: { selector: picked.selector, html: picked.html, file: previewFile.replace(/^\/+/, '').slice(0, REPAIR_LIMITS.file) },
    });
    if (!r.ok) setError(r.error ?? 'Không gửi được');
    else {
      setEditText('');
      setPicked(null);
    }
  };

  const decide = (allow: boolean) => {
    if (ask) void answerPermission(cfg, ask.requestId, allow);
  };

  return (
    <>
      <header className="hud top">
        <div className="panel group">
          <span className="brand" data-text="CLAUDE HQ">CLAUDE HQ</span>
          <span className={`dot ${connected ? 'on' : ''}`} title={connected ? 'Đã kết nối' : 'Mất kết nối'} />
          <button
            type="button"
            className={`pill modebtn ${live ? 'live' : ''}`}
            disabled={!status || running}
            title={running ? 'Chờ lượt chạy hiện tại xong rồi mới đổi được' : live ? 'Đang dùng Claude Code thật. Bấm để về demo' : 'Đang chạy demo miễn phí. Bấm để chuyển sang LIVE'}
            onClick={() => void switchMode()}
          >
            {status ? (live ? 'LIVE' : 'DEMO') : '...'}
          </button>
          {gathering && <span className="running">▌ các agent đang về chỗ…</span>}
          {running && <span className="running">▌ đang chạy</span>}
        </div>
        <div className="panel group">
          <button type="button" aria-pressed={sheet === 'preview'} onClick={() => toggle('preview')}>
            {sheet === 'preview' ? 'Ẩn xem trước' : 'Xem trước'}
          </button>
          <button type="button" aria-pressed={sheet === 'stats'} onClick={() => toggle('stats')}>
            {sheet === 'stats' ? 'Ẩn thống kê' : 'Thống kê'}
          </button>
          <button type="button" aria-pressed={sheet === 'code'} title="Xem agent đang viết code và chạy lệnh theo thời gian thực" onClick={() => toggle('code')}>Code</button>
          <button type="button" aria-pressed={sheet === 'wardrobe'} onClick={() => toggle('wardrobe')}>Agents</button>
          <button type="button" aria-pressed={sheet === 'prompt'} title="Soạn prompt cùng agent Prompt trước khi giao việc" onClick={() => toggle('prompt')}>Prompt</button>
          <button type="button" disabled={running || gathering} title={running ? 'Chờ lượt chạy hiện tại xong rồi mới làm mới được' : 'Xoá hết agent và bắt đầu lại từ đầu'} onClick={() => void resetAll()}>Làm mới</button>
          <button type="button" className="ghost" aria-label={`Thời gian trong ngày: ${TIME_LABEL[timeMode]}. Bấm để đổi`} onClick={cycleTime}>{TIME_LABEL[timeMode]}</button>
          <span className="muted">{agents.length} agent</span>
          <span className="stat" aria-label={`Tổng token đã dùng: ${store.totalTokens()}`} title="Tổng token đã dùng (vào + ra)">
            <small>TOKEN</small>
            <b className="gauge">{formatTokens(store.totalTokens())}</b>
          </span>
          <span className="stat" aria-label="Tổng chi phí" title="Tổng chi phí">
            <small>CHI PHÍ</small>
            <b className="gauge">${store.totalCost().toFixed(2)}</b>
          </span>
        </div>
      </header>

      {!connected && (
        <div className="hud toast panel">Chưa nối được cầu nối. Hãy chạy <b>npm run server</b> rồi tải lại trang.</div>
      )}
      {error && <div className="hud toast panel" style={{ top: 120, borderColor: 'var(--red)' }}>{error}</div>}
      {store.refined && store.refined.optimized !== hideRefined && (
        <aside className="hud refined panel" aria-label="Prompt đã được viết lại">
          <div className="rhead">
            <b>✨ Agent Prompt đã viết lại yêu cầu</b>
            <button type="button" className="ghost" aria-label="Đóng thẻ prompt" onClick={() => setHideRefined(store.refined?.optimized ?? '')}>✕</button>
          </div>
          <p className="orig">Bạn gõ: {store.refined.original}</p>
          <pre>{store.refined.optimized}</pre>
        </aside>
      )}

      <div className="hud dock">
      <Roster agents={agents} selectedId={store.selectedId} nameOf={nameOf} onSelect={(id) => store.select(id)} />

      <Ticker events={store.events} labelOf={labelOf} />

      <form
        className="bar"
        onSubmit={(e) => {
          e.preventDefault();
          void send();
        }}
      >
        <div className="panel">
          <select aria-label="Agent" name="agent" value={role} onChange={(e) => { setRole(e.target.value as Role | 'auto'); setSkill(''); }}>
            <option value="auto">Tự động (Orchestrator)</option>
            {ROLES.map((r) => <option key={r} value={r}>{ROLE_INFO[r].label}</option>)}
          </select>
          <select aria-label="Skill" name="skill" value={skill} disabled={role === 'auto'} onChange={(e) => setSkill(e.target.value)}>
            <option value="">Skill: để agent tự chọn</option>
            {skills.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
          <label className="toggle" title="Bật: agent Prompt viết lại yêu cầu cho chi tiết và đầy đủ, rồi mới chuyển cho Orchestrator. Tắt: gửi thẳng như bạn gõ.">
            <input type="checkbox" name="refine" checked={refine} onChange={(e) => setRefine(e.target.checked)} />
            ✨ Prompt
          </label>
          <label className="toggle" title="Bật: agent làm việc không hỏi, tự cho phép mọi thao tác ghi file và chạy lệnh trong thư mục dự án. Tắt: mỗi lần đều hỏi Cho phép / Từ chối.">
            <input type="checkbox" name="autoAllow" checked={autoAllow} onChange={(e) => changeAutoAllow(e.target.checked)} />
            ⚡ Tự duyệt
          </label>
        </div>
        {live && (
          <div className="panel">
            <input aria-label="Thư mục dự án" name="cwd" placeholder={status?.cwd ?? 'Thư mục dự án'} value={cwd} onChange={(e) => setCwd(e.target.value)} />
          </div>
        )}
        <div className="panel grow">
          <input
            className="prompt"
            aria-label="Yêu cầu"
            name="prompt"
            placeholder={live ? 'Bạn muốn làm gì? Ví dụ: thiết kế trang chủ cho quán cà phê' : 'Chế độ demo: bấm Gửi để xem các agent làm việc'}
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
          />
          {gathering ? (
            <button type="button" title="Đưa tất cả agent về đúng chỗ làm việc ngay, không chờ đi bộ" onClick={() => skipRef.current?.()}>⏭ Bỏ qua</button>
          ) : running ? (
            <button type="button" className="danger" onClick={() => void interrupt(cfg)}>Dừng</button>
          ) : (
            <>
              {canResume && (
                <button type="button" title="Lượt trước bị dừng giữa chừng. Làm tiếp từ các file đã có, không làm lại từ đầu." onClick={() => void resume()}>▶ Làm tiếp</button>
              )}
              <button type="submit" disabled={!connected}>Gửi</button>
            </>
          )}
        </div>
      </form>
      </div>

      {open && (
        <aside className="hud preview panel" aria-label="Bảng bên">
          <div className="tabs" role="tablist" aria-label="Chọn nội dung">
            <button type="button" role="tab" aria-selected={sheet === 'preview'} className="tab" onClick={() => setSheet('preview')}>Xem trước</button>
            <button type="button" role="tab" aria-selected={sheet === 'code'} className="tab" onClick={() => setSheet('code')}>Code{store.code.length > 0 ? ` (${store.code.length})` : ''}</button>
            <button type="button" role="tab" aria-selected={sheet === 'stats'} className="tab" onClick={() => setSheet('stats')}>Thống kê</button>
            <button type="button" role="tab" aria-selected={sheet === 'wardrobe'} className="tab" onClick={() => setSheet('wardrobe')}>Agents</button>
            <button type="button" role="tab" aria-selected={sheet === 'prompt'} className="tab" onClick={() => setSheet('prompt')}>Prompt</button>
            {selected && (
              <button type="button" role="tab" aria-selected={sheet === 'agent'} className="tab" onClick={() => setSheet('agent')}>
                {nameOf(selected.id) || ROLE_INFO[selected.role].label}
              </button>
            )}
            <button type="button" className="tab close" aria-label="Đóng bảng bên" onClick={closeSheet}>✕</button>
          </div>

          <div className="pane" hidden={sheet !== 'preview'}>
            <div className="head">
              <input aria-label="File xem trước" name="previewFile" value={previewFile} onChange={(e) => setPreviewFile(e.target.value)} />
              <button type="button" onClick={() => setPreviewKey((k) => k + 1)}>Tải lại</button>
              <a href={previewUrl} target="_blank" rel="noopener noreferrer">Mở tab mới</a>
              <button
                type="button"
                aria-pressed={picking}
                disabled={!live || running || gathering}
                title={live ? 'Bấm vào một phần tử trong trang để nhờ agent Designer chỉnh giao diện hoặc hiệu ứng của nó' : 'Chỉ dùng được ở chế độ LIVE'}
                onClick={togglePick}
              >
                {picking ? 'Bấm vào trang…' : '✎ Sửa trực tiếp'}
              </button>
            </div>
            <div className="path">{status?.cwd ?? ''}</div>
            {picked && (
              <form
                className="editbox"
                onSubmit={(e) => {
                  e.preventDefault();
                  void sendEdit();
                }}
              >
                <div className="muted" title={picked.html}>Đã chọn: <code>{picked.selector}</code></div>
                <select aria-label="Skill chỉnh giao diện" name="editSkill" value={editSkill} onChange={(e) => setEditSkill(e.target.value)}>
                  <option value="">Skill: {DEFAULT_REPAIR_SKILL} (mặc định)</option>
                  {ROLE_INFO.designer.skills.map((s) => <option key={s} value={s}>{s}</option>)}
                </select>
                <div className="row">
                  <input
                    aria-label="Muốn chỉnh gì"
                    name="editText"
                    placeholder="Muốn chỉnh gì? Ví dụ: đổi nút này sang xanh, thêm hiệu ứng nổi khi rê chuột"
                    value={editText}
                    onChange={(e) => setEditText(e.target.value)}
                    autoFocus
                  />
                  <button type="submit" disabled={!editText.trim() || running || gathering}>Sửa</button>
                  <button type="button" className="ghost" onClick={() => setPicked(null)}>Bỏ chọn</button>
                </div>
              </form>
            )}
            <iframe ref={frameRef} key={previewKey} src={previewUrl} title="Xem trước dự án" sandbox="allow-scripts allow-forms allow-popups" />
          </div>

          {sheet === 'code' && (
            <div className="pane">
              <CodeScreen entries={store.code} labelOf={labelOf} running={running} />
            </div>
          )}

          {sheet === 'stats' && (
            <div className="pane scroll">
              <StatsBoard agents={agents} nameOf={nameOf} onSelect={(id) => { if (store.selectedId !== id) store.select(id); else setSheet('agent'); }} />
            </div>
          )}

          {sheet === 'wardrobe' && (
            <div className="pane scroll">
              <Wardrobe agents={agents} nameOf={nameOf} onCreate={createAgent} onChangeRole={changeRole} onRemove={removeAgent} />
            </div>
          )}

          {/* Always mounted (only hidden), so what the user typed survives switching tabs. */}
          <div className="pane scroll" hidden={sheet !== 'prompt'}>
            <PromptDesk composed={store.composed} busy={running || gathering} onCompose={compose} onSend={(text, files) => (gathering ? Promise.resolve(false) : dispatch(text, false, files))} onUpload={(file) => uploadFile(cfg, file)} />
          </div>

          {sheet === 'agent' && selected && (
            <div className="pane scroll">
              <AgentPanel agent={selected} events={store.events} labelOf={labelOf} name={nameOf(selected.id)} onRename={(n) => store.setName(selected.id, n)} onClose={() => store.select(null)} />
            </div>
          )}
        </aside>
      )}

      {ask && (
        <Clearance
          key={ask.requestId}
          prompt={ask}
          agentLabel={store.world.agents[ask.agentId] ? nameOf(ask.agentId) || ROLE_INFO[store.world.agents[ask.agentId]!.role].label : 'Agent'}
          queued={store.prompts.length - 1}
          onDecide={decide}
        />
      )}
    </>
  );
}
