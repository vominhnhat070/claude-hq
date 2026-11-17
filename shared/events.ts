import { z } from 'zod';
import { ROLES } from './roles';

const ts = z.number().int().nonnegative();
const agentId = z.string().min(1);
const role = z.enum(ROLES);

export const AgentEventSchema = z.discriminatedUnion('type', [
  z.object({ type: z.literal('agent_started'), ts, agentId, role, task: z.string(), parentId: agentId.optional() }),
  /** A new, idle agent (made in the wardrobe). It has no task yet. */
  z.object({ type: z.literal('agent_registered'), ts, agentId, role }),
  z.object({ type: z.literal('skill_invoked'), ts, agentId, skill: z.string().min(1), args: z.string().optional() }),
  z.object({ type: z.literal('tool_call'), ts, agentId, tool: z.string().min(1), summary: z.string().optional() }),
  z.object({ type: z.literal('thinking'), ts, agentId }),
  z.object({ type: z.literal('waiting'), ts, agentId, reason: z.enum(['queue', 'permission']) }),
  z.object({
    type: z.literal('permission_request'),
    ts,
    agentId,
    requestId: z.string().min(1),
    tool: z.string().min(1),
    summary: z.string(),
  }),
  z.object({ type: z.literal('handoff'), ts, fromAgentId: agentId, toAgentId: agentId, note: z.string().optional() }),
  z.object({ type: z.literal('role_changed'), ts, agentId, role }),
  z.object({
    type: z.literal('usage'),
    ts,
    agentId,
    inputTokens: z.number().nonnegative(),
    outputTokens: z.number().nonnegative(),
    costUsd: z.number().nonnegative(),
  }),
  z.object({ type: z.literal('agent_done'), ts, agentId, result: z.string().optional() }),
  z.object({ type: z.literal('agent_error'), ts, agentId, message: z.string() }),
]);

export type AgentEvent = z.infer<typeof AgentEventSchema>;

export type ParseResult = { ok: true; event: AgentEvent } | { ok: false; error: string };

export function parseEvent(raw: unknown): ParseResult {
  const r = AgentEventSchema.safeParse(raw);
  if (r.success) return { ok: true, event: r.data };
  const error = r.error.issues.map((i) => `${i.path.join('.') || '(root)'}: ${i.message}`).join('; ');
  return { ok: false, error };
}
