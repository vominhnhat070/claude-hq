import type { Zone } from '../../shared/roles';

export const GRID_SIZE = 12;

export interface ZoneRect {
  gx: number;
  gy: number;
  w: number;
  h: number;
  label: string;
  color: number;
}

export const ZONES: Record<Zone, ZoneRect> = {
  code: { gx: 1, gy: 1, w: 3, h: 3, label: 'CODE ROOM', color: 0x22d3ee },
  data: { gx: 5, gy: 1, w: 2, h: 3, label: 'DATA ROOM', color: 0x38bdf8 },
  research: { gx: 8, gy: 1, w: 3, h: 3, label: 'RESEARCH LIBRARY', color: 0xa78bfa },
  writing: { gx: 8, gy: 4, w: 3, h: 1, label: 'WRITING DESK', color: 0xfbbf24 },
  wardrobe: { gx: 0, gy: 5, w: 2, h: 2, label: 'WARDROBE', color: 0xf472b6 },
  orchestrator: { gx: 4, gy: 5, w: 4, h: 2, label: 'ORCHESTRATOR', color: 0xfb923c },
  prompt: { gx: 8, gy: 5, w: 2, h: 2, label: 'PROMPT DESK', color: 0xa78bfa },
  qa: { gx: 1, gy: 8, w: 3, h: 3, label: 'QA LAB', color: 0x4ade80 },
  security: { gx: 5, gy: 9, w: 2, h: 2, label: 'SECURITY GATE', color: 0xf87171 },
  design: { gx: 8, gy: 8, w: 3, h: 3, label: 'DESIGN STUDIO', color: 0xc084fc },
};

/** Where several agents standing in the same room stay out of each other's way (offsets from the room's centre). */
export const SLOTS = [[-0.7, -0.2], [0.7, 0.3], [-0.4, 0.8], [0.5, -0.7]] as const;

export function zoneCenter(zone: Zone): { x: number; y: number } {
  const z = ZONES[zone];
  return { x: z.gx + z.w / 2, y: z.gy + z.h / 2 };
}
