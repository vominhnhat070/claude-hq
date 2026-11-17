import { useEffect, useRef, useState, type ClipboardEvent, type DragEvent } from 'react';
import { MAX_FILES, attachProblem, formatSize, isImageName } from '../../shared/attachments';
import type { UploadResult } from '../data/bridge';

export interface Composed {
  text: string;
  error?: string;
  /** Goes up on every round, so an identical answer is still noticed. */
  n: number;
}

/** One attached file or picture: shown as soon as it is chosen, usable once its upload is done. */
interface Item {
  key: number;
  name: string;
  size: number;
  image: boolean;
  /** Local preview of a picture; released when the item goes away. */
  preview?: string;
  state: 'uploading' | 'ready' | 'error';
  /** Id given by the bridge, used to attach the file to a request. */
  id?: string;
  error?: string;
}

interface Props {
  composed: Composed | null;
  /** A task or another round is running, or the agents are walking back to their desks. */
  busy: boolean;
  /** Asks the prompt agent for one round. Resolves false when the request could not be sent. */
  onCompose: (p: { idea: string; current: string; feedback: string; files: string[] }) => Promise<boolean>;
  /** Hands the finished prompt, with its files, to the orchestrator. Resolves false when it could not be sent. */
  onSend: (text: string, files: string[]) => Promise<boolean>;
  /** Uploads one file to the bridge. */
  onUpload: (file: File) => Promise<UploadResult>;
}

/**
 * The prompt agent's workspace. The user writes an idea, reads the prompt the agent made of it, adds comments,
 * data, pictures and files until it is right, and only then sends it to the orchestrator. Nothing runs until that last click.
 */
export function PromptDesk({ composed, busy, onCompose, onSend, onUpload }: Props) {
  const [idea, setIdea] = useState('');
  const [current, setCurrent] = useState(composed?.text ?? '');
  const [feedback, setFeedback] = useState('');
  const [working, setWorking] = useState(false);
  const [note, setNote] = useState('');
  const [items, setItems] = useState<Item[]>([]);
  const [dragging, setDragging] = useState(false);
  const workingRef = useRef(false);
  const seen = useRef(composed?.n ?? 0);
  const nextKey = useRef(1);
  const itemsRef = useRef<Item[]>([]);
  const picker = useRef<HTMLInputElement>(null);
  workingRef.current = working;
  itemsRef.current = items;

  // A round of ours came back: show its prompt (or why there is none). Rounds we did not ask for never overwrite the user's edits.
  useEffect(() => {
    if (!composed || composed.n === seen.current) return;
    seen.current = composed.n;
    if (!workingRef.current) return;
    setWorking(false);
    if (composed.error) {
      setNote(composed.error);
    } else {
      setNote('');
      setCurrent(composed.text);
      setFeedback('');
    }
  }, [composed]);

  // If the run ended without an answer (for example it was stopped), do not stay "writing" for ever.
  useEffect(() => {
    if (!working || busy) return;
    const t = setTimeout(() => setWorking(false), 2500);
    return () => clearTimeout(t);
  }, [working, busy]);

  // Previews of pictures are released when the page closes.
  useEffect(() => () => itemsRef.current.forEach((i) => i.preview && URL.revokeObjectURL(i.preview)), []);

  const uploading = items.some((i) => i.state === 'uploading');
  const readyIds = items.flatMap((i) => (i.state === 'ready' && i.id ? [i.id] : []));
  const hasPrompt = current.trim().length > 0;
  const canWrite = !busy && !working && !uploading && (hasPrompt ? feedback.trim().length > 0 : idea.trim().length > 0);

  const patch = (key: number, change: Partial<Item>) => setItems((list) => list.map((i) => (i.key === key ? { ...i, ...change } : i)));

  const addFiles = (picked: File[]) => {
    if (picked.length === 0) return;
    const problems: string[] = [];
    let room = MAX_FILES - itemsRef.current.filter((i) => i.state !== 'error').length;
    for (const original of picked) {
      // A pasted screenshot is always called "image.png"; give each a name of its own.
      const file = original.name === 'image.png' ? new File([original], `anh-dan-${new Date().toTimeString().slice(0, 8).replace(/:/g, '')}-${nextKey.current}.png`, { type: original.type }) : original;
      const problem = attachProblem(file.name, file.size);
      if (problem) {
        problems.push(problem);
        continue;
      }
      if (room <= 0) {
        problems.push(`Chỉ đính kèm tối đa ${MAX_FILES} tệp. Bỏ qua: ${file.name}`);
        continue;
      }
      room--;
      const key = nextKey.current++;
      const image = isImageName(file.name);
      setItems((list) => [...list, { key, name: file.name, size: file.size, image, state: 'uploading', ...(image ? { preview: URL.createObjectURL(file) } : {}) }]);
      void onUpload(file).then((r) => patch(key, r.ok ? { state: 'ready', id: r.id } : { state: 'error', error: r.error }));
    }
    setNote(problems.join(' '));
  };

  const remove = (key: number) => {
    const item = itemsRef.current.find((i) => i.key === key);
    if (item?.preview) URL.revokeObjectURL(item.preview);
    setItems((list) => list.filter((i) => i.key !== key));
  };

  const onPaste = (e: ClipboardEvent) => {
    const files = Array.from(e.clipboardData.files);
    if (files.length === 0) return;
    e.preventDefault();
    addFiles(files);
  };

  const hasFiles = (e: DragEvent) => Array.from(e.dataTransfer.types).includes('Files');
  const onDragOver = (e: DragEvent) => {
    if (!hasFiles(e)) return;
    e.preventDefault();
    setDragging(true);
  };
  const onDrop = (e: DragEvent) => {
    if (!hasFiles(e)) return;
    e.preventDefault();
    setDragging(false);
    addFiles(Array.from(e.dataTransfer.files));
  };

  const write = async () => {
    setNote('');
    setWorking(true);
    const ok = await onCompose({ idea: idea.trim(), current: current.trim(), feedback: feedback.trim(), files: readyIds });
    if (!ok) setWorking(false);
  };

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(current);
      setNote('Đã sao chép prompt.');
    } catch {
      setNote('Không sao chép tự động được. Hãy bôi đen rồi nhấn Ctrl+C.');
    }
  };

  const send = async () => {
    if (await onSend(current.trim(), readyIds)) setNote('Đã gửi cho Orchestrator.');
  };

  const startOver = () => {
    items.forEach((i) => i.preview && URL.revokeObjectURL(i.preview));
    setItems([]);
    setIdea('');
    setCurrent('');
    setFeedback('');
    setNote('');
  };

  return (
    <section
      className={`promptdesk${dragging ? ' dragging' : ''}`}
      aria-label="Soạn prompt với agent Prompt"
      onPaste={onPaste}
      onDragOver={onDragOver}
      onDragLeave={() => setDragging(false)}
      onDrop={onDrop}
    >
      <p className="muted">
        Soạn ý của bạn, agent Prompt sẽ viết thành prompt đầy đủ. Bạn thêm ý kiến, dữ liệu, ảnh hoặc tệp cho tới khi ưng ý, rồi mới gửi cho Orchestrator.
        Chưa có gì chạy cho tới khi bạn bấm <b>Gửi cho Orchestrator</b>.
      </p>

      <label>
        <span>1. Ý của bạn</span>
        <textarea name="idea" rows={3} value={idea} onChange={(e) => setIdea(e.target.value)} placeholder="Ví dụ: làm trang chủ cho quán cà phê" />
      </label>

      <label>
        <span>2. Prompt hiện tại (sửa tay được)</span>
        <textarea
          name="current"
          rows={11}
          value={current}
          onChange={(e) => setCurrent(e.target.value)}
          placeholder={working ? 'Agent Prompt đang viết…' : 'Prompt sẽ hiện ở đây sau khi bấm Viết prompt. Bạn cũng có thể tự dán prompt có sẵn vào để cải thiện.'}
        />
      </label>

      <label>
        <span>3. Ý kiến và dữ liệu thêm</span>
        <textarea
          name="feedback"
          rows={4}
          value={feedback}
          onChange={(e) => setFeedback(e.target.value)}
          placeholder="Ví dụ: thêm phần bảo mật. Hoặc dán dữ liệu, tài liệu, ví dụ. Hoặc ghi đường dẫn file trong dự án, agent sẽ tự đọc."
        />
      </label>

      <div className="attach">
        <span>4. Ảnh và tệp đính kèm ({items.filter((i) => i.state !== 'error').length}/{MAX_FILES})</span>
        <div className="dropzone">
          <p>Kéo thả ảnh hoặc tệp vào đây, hoặc dán ảnh bằng Ctrl+V. Mỗi tệp tối đa 50 MB.</p>
          <button type="button" className="ghost" onClick={() => picker.current?.click()}>Chọn ảnh / tệp…</button>
          <input
            ref={picker}
            type="file"
            multiple
            hidden
            onChange={(e) => {
              addFiles(Array.from(e.target.files ?? []));
              e.target.value = '';
            }}
          />
        </div>
        {items.length > 0 && (
          <ul className="files">
            {items.map((i) => (
              <li key={i.key} className={i.state}>
                {i.preview ? <img src={i.preview} alt="" /> : <span className="fileicon" aria-hidden="true">📄</span>}
                <span className="fname" title={i.name}>{i.name}</span>
                <span className="fmeta">
                  {i.state === 'uploading' ? 'đang tải lên…' : i.state === 'error' ? i.error ?? 'lỗi' : formatSize(i.size)}
                </span>
                <button type="button" className="ghost" aria-label={`Bỏ ${i.name}`} onClick={() => remove(i.key)}>✕</button>
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="acts">
        <button type="button" disabled={!canWrite} onClick={() => void write()}>
          {working ? 'Đang viết…' : hasPrompt ? 'Viết lại theo ý kiến' : 'Viết prompt'}
        </button>
        <button type="button" disabled={!hasPrompt} onClick={() => void copy()}>Sao chép</button>
        <button type="button" className="primary" disabled={!hasPrompt || busy || working || uploading} onClick={() => void send()}>Gửi cho Orchestrator</button>
        <button type="button" className="ghost" disabled={working} onClick={startOver}>Làm lại từ đầu</button>
      </div>
      {note && <p className="note" role="status">{note}</p>}
    </section>
  );
}
