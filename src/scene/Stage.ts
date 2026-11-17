import { Application, Container, Graphics } from 'pixi.js';
import { ROLE_INFO, type Zone } from '../../shared/roles';
import { systemHealth } from '../../shared/world';
import { AgentLayer } from '../agents/AgentLayer';
import type { OfficeStore } from '../data/officeStore';
import { Office } from './Office';

/** The whole office map in pixels (the scene is drawn at this size and scaled to fit the window). */
const SCENE_W = Office.width;
const SCENE_H = Office.height;
/** Room kept free above the office for the top bar. */
const TOP_BAR = 76;
/** Used when the bottom dock cannot be measured. */
const DEFAULT_DOCK = 220;

/** Bright lights, dimmed lights, or a slow automatic cycle between them. */
export type TimeMode = 'day' | 'night' | 'auto';

/** Seconds for one full bright-to-dim turn in the automatic mode. */
const DAY_LENGTH = 240;

export class Stage {
  private timeMode: TimeMode = 'day';
  /** 0 = bright, 1 = dim; eases toward the target so a switch looks like the lights fading. */
  private night = 0;
  private app = new Application();
  /** Created in mount(), after the web fonts are ready, so label widths are measured correctly. */
  private office!: Office;
  private world = new Container();
  private alert = new Graphics();
  private layer: AgentLayer | null = null;
  private store: OfficeStore | null = null;
  private t = 0;
  private reduced = false;
  private destroyed = false;
  private glitchG = new Graphics();
  private glitchUntil = 0;
  private baseX = 0;
  private wasAlert = false;
  private wasRunning = false;
  /** Frames counted in the current measuring window, and how many windows in a row were too slow. */
  private frames = 0;
  private windowStart = 0;
  private slowWindows = 0;
  private low = false;
  private dockWatcher: ResizeObserver | null = null;

  async mount(el: HTMLElement, store: OfficeStore): Promise<void> {
    await this.app.init({
      resizeTo: el,
      antialias: true,
      backgroundColor: 0x000000,
      resolution: Math.min(window.devicePixelRatio || 1, 2),
      autoDensity: true,
    });
    if (this.destroyed) {
      this.app.destroy(true, { children: true });
      return;
    }
    this.store = store;
    el.appendChild(this.app.canvas);

    this.reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    this.office = new Office();
    this.office.reducedMotion = this.reduced;
    if (new URLSearchParams(location.search).get('quality') === 'low') this.setLowQuality(true);

    this.world.addChild(this.office);
    this.app.stage.addChild(this.world, this.glitchG, this.alert);
    this.layer = new AgentLayer(this.office.actors, store, this.office);

    this.layout();
    this.app.renderer.on('resize', () => this.layout());
    // The dock at the bottom (agent cards, command bar) changes height; refit the office when it does.
    const dock = document.querySelector('.dock');
    if (dock && typeof ResizeObserver !== 'undefined') {
      this.dockWatcher = new ResizeObserver(() => this.layout());
      this.dockWatcher.observe(dock);
    }
    this.app.ticker.add((ticker) => this.tick(ticker.deltaMS));
  }

  setTimeMode(mode: TimeMode): void {
    this.timeMode = mode;
  }

  private updateDaylight(dt: number): void {
    // Auto starts at midday, spends a while at each end, and moves smoothly in between.
    const auto = Math.min(1, Math.max(0, 0.5 + 0.9 * Math.sin((this.t / DAY_LENGTH) * Math.PI * 2 - Math.PI / 2)));
    const target = this.timeMode === 'night' ? 1 : this.timeMode === 'auto' ? auto : 0;
    this.night = this.reduced || this.timeMode === 'auto' ? target : this.night + (target - this.night) * Math.min(1, dt * 2.5);
    this.office.setNight(this.night);
  }

  destroy(): void {
    this.destroyed = true;
    this.dockWatcher?.disconnect();
    if (this.store) this.app.destroy(true, { children: true });
  }

  private layout(): void {
    const { width: w, height: h } = this.app.screen;
    const dock = document.querySelector('.dock')?.getBoundingClientRect().height ?? DEFAULT_DOCK;
    const availH = Math.max(160, h - TOP_BAR - dock - 8);
    const s = Math.min((w - 16) / SCENE_W, availH / SCENE_H, 2);
    this.world.scale.set(s);
    this.baseX = (w - SCENE_W * s) / 2;
    this.world.position.set(this.baseX, TOP_BAR + (availH - SCENE_H * s) / 2);
  }

  /** Effects that react to what is happening: alert glitch, light sweep on run start, glowing busy rooms. */
  private syncAtmosphere(alerting: boolean): void {
    const store = this.store;
    if (!store) return;

    document.body.classList.toggle('alert', alerting);
    if (alerting && !this.wasAlert && !this.reduced) {
      this.glitchUntil = this.t + 0.7;
      document.body.classList.add('glitch');
      window.setTimeout(() => document.body.classList.remove('glitch'), 1100);
    }
    this.wasAlert = alerting;

    const running = store.status?.running ?? false;
    if (running && !this.wasRunning) this.office.sweep();
    this.wasRunning = running;

    const busy = new Set<Zone>();
    for (const a of Object.values(store.world.agents)) {
      if (a.status === 'thinking' || a.status === 'tool_call' || a.status === 'waiting') busy.add(ROLE_INFO[a.role].zone);
    }
    this.office.setActiveZones(busy);

    // On a new error the picture shakes for a moment and a few red bars flash by.
    const g = this.glitchG;
    g.clear();
    const on = this.t < this.glitchUntil;
    this.world.x = this.baseX + (on ? (Math.random() - 0.5) * 10 : 0);
    if (!on) return;
    const { width: w, height: h } = this.app.screen;
    for (let i = 0; i < 5; i++) {
      g.rect(0, Math.random() * h, w, 3 + Math.random() * 16).fill({ color: Math.random() > 0.5 ? 0xdc2626 : 0xec4899, alpha: 0.06 + Math.random() * 0.1 });
    }
  }

  /**
   * Watches the frame rate. After three slow 2-second windows in a row it switches to low quality (and stays there);
   * adding ?quality=low to the address starts in low quality.
   */
  private watchFrameRate(): void {
    if (this.low) return;
    this.frames++;
    const elapsed = this.t - this.windowStart;
    if (elapsed < 2) return;
    const fps = this.frames / elapsed;
    this.frames = 0;
    this.windowStart = this.t;
    this.slowWindows = fps < 35 ? this.slowWindows + 1 : 0;
    if (this.slowWindows >= 3) this.setLowQuality(true);
  }

  /** Call every agent back to its desk before a new task (the page then waits for isGathered, or Skip). */
  startGather(): void {
    this.layer?.startGather();
  }

  endGather(): void {
    this.layer?.endGather();
  }

  isGathered(): boolean {
    return this.layer?.isGathered() ?? true;
  }

  /** Skip: every agent is at its desk at once. */
  snapToDesks(): void {
    this.layer?.snapToDesks();
  }

  setLowQuality(low: boolean): void {
    this.low = low;
    this.office?.setLowQuality(low);
    document.body.classList.toggle('low-quality', low);
  }

  private tick(dtMs: number): void {
    this.t += dtMs / 1000;
    this.watchFrameRate();
    this.updateDaylight(dtMs / 1000);
    this.office.update(this.t);
    this.layer?.update(dtMs, this.t, this.reduced);

    const alerting = this.store ? systemHealth(this.store.world) === 'alert' : false;
    this.office.setHealth(alerting ? 'alert' : 'ok');
    this.syncAtmosphere(alerting);
    const { width: w, height: h } = this.app.screen;
    this.alert.clear();
    if (alerting) {
      const pulse = this.reduced ? 0.12 : 0.1 + (Math.sin(this.t * 6) * 0.5 + 0.5) * 0.14;
      this.alert.rect(0, 0, w, h).fill({ color: 0xdc2626, alpha: pulse * 0.22 });
      this.alert.rect(0, 0, w, h).stroke({ width: 8, color: 0xdc2626, alpha: Math.min(1, pulse * 2.4) });
    }
  }
}
