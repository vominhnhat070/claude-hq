import path from 'node:path';

const MIME: Record<string, string> = {
  '.html': 'text/html; charset=utf-8',
  '.htm': 'text/html; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.gif': 'image/gif',
  '.webp': 'image/webp',
  '.avif': 'image/avif',
  '.ico': 'image/x-icon',
  '.woff': 'font/woff',
  '.woff2': 'font/woff2',
  '.ttf': 'font/ttf',
  '.txt': 'text/plain; charset=utf-8',
};

/**
 * Script added to every previewed HTML page for "direct edit". It does nothing until the parent window sends
 * {type:'hq-pick', on:true}; then hovering outlines an element and a click reports it (selector + HTML) to the parent.
 * The page runs in an opaque-origin sandbox, so postMessage with '*' is the only way across; the parent checks e.source.
 */
const PICKER_SCRIPT = `<script data-hq-picker>(function(){
var on=false,box=null,last=null;
function sel(el){var p=[];while(el&&el.nodeType===1&&p.length<6){var s=el.tagName.toLowerCase();
if(el.id){p.unshift(s+'#'+CSS.escape(el.id));break}
var c=(el.getAttribute('class')||'').trim().split(/\\s+/).filter(Boolean).slice(0,2);
if(c.length)s+='.'+c.map(function(x){return CSS.escape(x)}).join('.');
var par=el.parentElement;if(par){var same=Array.prototype.filter.call(par.children,function(n){return n.tagName===el.tagName});
if(same.length>1)s+=':nth-of-type('+(same.indexOf(el)+1)+')'}
p.unshift(s);el=el.parentElement}return p.join(' > ')}
function mark(el){if(!box){box=document.createElement('div');
box.style.cssText='position:fixed;pointer-events:none;z-index:2147483647;border:2px solid #7c3aed;background:rgba(124,58,237,.12);border-radius:3px';
document.documentElement.appendChild(box)}
if(!el){box.style.display='none';return}
var r=el.getBoundingClientRect();box.style.display='block';
box.style.left=r.left+'px';box.style.top=r.top+'px';box.style.width=r.width+'px';box.style.height=r.height+'px'}
function target(e){var t=e.target;return t&&t.nodeType===1&&t!==box&&t!==document.documentElement&&t!==document.body?t:null}
document.addEventListener('mouseover',function(e){if(!on)return;last=target(e);mark(last)},true);
document.addEventListener('click',function(e){if(!on)return;var t=target(e);e.preventDefault();e.stopPropagation();if(!t)return;
parent.postMessage({type:'hq-picked',selector:sel(t),html:t.outerHTML.slice(0,3000)},'*')},true);
window.addEventListener('message',function(e){var d=e.data;if(!d||d.type!=='hq-pick')return;on=!!d.on;if(!on)mark(null);
document.documentElement.style.cursor=on?'crosshair':''});
})();</script>`;

/** Adds the picker to an HTML page, just before </body> (or at the end when there is none). */
export function injectPicker(html: string): string {
  const i = html.search(/<\/body\s*>/i);
  return i === -1 ? html + PICKER_SCRIPT : html.slice(0, i) + PICKER_SCRIPT + html.slice(i);
}

/** Content type for a file the preview may serve, or null when it must not be served. */
export function mimeFor(file: string): string | null {
  return MIME[path.extname(file).toLowerCase()] ?? null;
}

/**
 * Maps the part of a preview URL after the token to a file inside `root`.
 * Returns null for anything that could leave the folder or expose secrets:
 * `..`, hidden files, node_modules, drive letters, null bytes, broken encoding.
 */
export function resolvePreviewPath(root: string, urlPath: string): string | null {
  let decoded: string;
  try {
    decoded = decodeURIComponent(urlPath);
  } catch {
    return null;
  }
  if (decoded.includes('\0')) return null;

  const segments = decoded.split(/[\\/]+/).filter((s) => s !== '');
  for (const s of segments) {
    if (s === '..' || s.startsWith('.') || s.includes(':') || s.toLowerCase() === 'node_modules') return null;
  }

  const base = path.resolve(root);
  const target = path.resolve(base, ...segments);
  return target === base || target.startsWith(base + path.sep) ? target : null;
}
