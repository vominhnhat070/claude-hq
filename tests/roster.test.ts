import { describe, it, expect } from 'vitest';
import { agentNameOf, buildRosterPrompt, missingAgents, requiredAgents } from '../shared/roster';

describe('requiredAgents', () => {
  it('a plain web page needs the designer, the coder and QA, with QA last', () => {
    const r = requiredAgents('Làm trang web giới thiệu một quán cà phê');
    expect(r).toEqual(expect.arrayContaining(['hq-designer', 'hq-coder', 'hq-qa']));
    expect(r[r.length - 1]).toBe('hq-qa');
  });

  it('page text brings the writer, pictures bring the researcher', () => {
    const r = requiredAgents('Làm website bán hàng có hình ảnh sản phẩm');
    expect(r).toContain('hq-writer');
    expect(r).toContain('hq-researcher');
  });

  it('stored data brings the data engineer', () => {
    expect(requiredAgents('Xây dựng ứng dụng quản lý đơn hàng, lưu vào cơ sở dữ liệu')).toContain('hq-data');
    expect(requiredAgents('Tạo app quản lý kho, xuất báo cáo Excel')).toContain('hq-data');
  });

  it('forms, logins and payments bring the security reviewer', () => {
    expect(requiredAgents('Làm trang web có form đăng nhập và thanh toán')).toContain('hq-security');
    expect(requiredAgents('Build a landing page with a signup form')).toContain('hq-security');
  });

  it('works with or without accents', () => {
    expect(requiredAgents('lam trang web co dang nhap')).toContain('hq-security');
    expect(requiredAgents('LÀM TRANG WEB CÓ ĐĂNG NHẬP')).toContain('hq-security');
  });

  it('asks for nothing when the request is not a build task', () => {
    expect(requiredAgents('Web là gì?')).toEqual([]);
    expect(requiredAgents('giải thích cho tôi API hoạt động thế nào')).toEqual([]);
    expect(requiredAgents('')).toEqual([]);
  });

  it('a simple page does not drag in the data engineer or security', () => {
    const r = requiredAgents('Làm trang web giới thiệu quán trà');
    expect(r).not.toContain('hq-data');
    expect(r).not.toContain('hq-security');
  });
});

describe('missingAgents and agentNameOf', () => {
  it('lists who never worked, in the required order', () => {
    expect(missingAgents(['hq-designer', 'hq-coder', 'hq-qa'], new Set(['hq-coder']))).toEqual(['hq-designer', 'hq-qa']);
    expect(missingAgents(['hq-coder'], new Set(['hq-coder']))).toEqual([]);
  });

  it('reads the team member out of a hand-over text', () => {
    expect(agentNameOf('hq-designer: Viết style.css')).toBe('hq-designer');
    expect(agentNameOf('skill ecc:build-fix')).toBeNull();
    expect(agentNameOf('general-purpose: x')).toBeNull();
  });
});

describe('buildRosterPrompt', () => {
  it('names the missing members, carries the original request and sends QA last', () => {
    const p = buildRosterPrompt('Làm trang cà phê', ['hq-security', 'hq-qa']);
    expect(p).toContain('hq-security, hq-qa');
    expect(p).toContain('hq-qa goes last');
    expect(p.endsWith('Làm trang cà phê')).toBe(true);
  });

  it('asks for QA again when QA itself was not missing', () => {
    expect(buildRosterPrompt('x', ['hq-security'])).toContain('run hq-qa again');
  });
});
