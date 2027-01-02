// @vitest-environment jsdom
// @vitest-environment-options {"url":"https://127.0.0.1:44777/"}
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';

const identity = '/api/v1/local-identity';
const actor = '30000000-0000-0000-0000-000000000001';
const workspace = '30000000-0000-0000-0000-000000000002';

let App: typeof import('../src/app').App;
// The page keeps an open request for as long as the window lives, so each case starts a new one.
beforeEach(async () => { vi.resetModules(); ({ App } = await import('../src/app')); });

function open(handlers: object, engineering = false) {
  Object.defineProperty(window, 'webkit', { configurable: true, value: { messageHandlers: { ...handlers, confluxorAccount: {
    postMessage: vi.fn().mockResolvedValue({ accessToken: 'synthetic-owner-session', expiresIn: 600 }),
  } } } });
  vi.spyOn(globalThis, 'fetch').mockImplementation(async input => {
    const path = new URL(String(input), location.origin).pathname;
    if (path === identity) return Response.json({ available: true, account: true });
    if (path === identity + '/engineering') return engineering ? Response.json({ available: true }) : new Response(null, { status: 404 });
    if (path === '/api/v1/identity') return Response.json({ principalId: actor });
    if (path === '/api/v1/session/workspaces') return Response.json({
      defaultPersonalWorkspace: workspace,
      entries: [{ id: workspace, relation: 'active', membershipRevision: 1, displayName: 'First limits fixture' }],
      nextAfter: null, asOfUtc: '2027-01-02T00:00:00Z',
    });
    if (path === `/api/v1/workspaces/${workspace}/membership`)
      return Response.json({ workspace, principal: actor, role: 'Administrator', status: 'Active', revision: 1 });
    return new Response(null, { status: 404 });
  });
  render(<App/>);
}
const offer = () => vi.fn().mockResolvedValue(true);
const fields = { usd: 'Spending limit (USD)', tokens: 'Output tokens', builds: 'Builds at the same time' };
async function fill(usd: string, tokens: string, builds: string) {
  const save = await screen.findByRole('button', { name: 'Save limits' });
  for (const [name, value] of [[fields.usd, usd], [fields.tokens, tokens], [fields.builds, builds]] as const)
    fireEvent.change(screen.getByLabelText(name), { target: { value } });
  return save as HTMLButtonElement;
}

afterEach(() => {
  cleanup();
  Reflect.deleteProperty(window, 'webkit');
  vi.restoreAllMocks();
  history.replaceState(null, '', '/');
});

it('sends exactly the limits that the owner entered', async () => {
  const postMessage = offer();
  open({ confluxorLimits: { postMessage } });
  fireEvent.click(await fill('25.50', '200000', '2'));
  expect((await screen.findByText('Limits saved.')).getAttribute('role')).toBe('status');
  expect(postMessage).toHaveBeenCalledExactlyOnceWith({ version: 1, workspace, memberUsd: '25.50', outputTokens: 200000, concurrentBuilds: 2 });
});

it('accepts the largest limits', async () => {
  const postMessage = offer();
  open({ confluxorLimits: { postMessage } });
  fireEvent.click(await fill('999999999999.999999', '100000000', '32'));
  await screen.findByText('Limits saved.');
  expect(postMessage).toHaveBeenCalledExactlyOnceWith({ version: 1, workspace, memberUsd: '999999999999.999999', outputTokens: 100000000, concurrentBuilds: 32 });
});

it('accepts a spending limit of zero', async () => {
  const postMessage = offer();
  open({ confluxorLimits: { postMessage } });
  fireEvent.click(await fill('0', '1', '1'));
  await screen.findByText('Limits saved.');
  expect(postMessage).toHaveBeenCalledExactlyOnceWith({ version: 1, workspace, memberUsd: '0', outputTokens: 1, concurrentBuilds: 1 });
});

it.each([['10000000', '10'], ['99999999', '19'], ['99999999', '29'], ['9', '30']])('accepts %s tokens and %s Builds', async (tokens, builds) => {
  const postMessage = offer();
  open({ confluxorLimits: { postMessage } });
  fireEvent.click(await fill(' 5 ', tokens, builds));
  await screen.findByText('Limits saved.');
  expect(postMessage).toHaveBeenCalledExactlyOnceWith({ version: 1, workspace, memberUsd: '5', outputTokens: +tokens, concurrentBuilds: +builds });
});

it('fills in nothing for the owner', async () => {
  open({ confluxorLimits: { postMessage: offer() } });
  await screen.findByRole('button', { name: 'Save limits' });
  for (const name of Object.values(fields)) expect((screen.getByLabelText(name) as HTMLInputElement).value).toBe('');
});

it.each([
  ['', '200000', '1'], ['-1', '200000', '1'], ['1e3', '200000', '1'], ['1,5', '200000', '1'], ['01', '200000', '1'],
  ['1.1234567', '200000', '1'], ['1000000000000', '200000', '1'], ['5.', '200000', '1'], ['٥', '200000', '1'],
  ['5', '', '1'], ['5', '0', '1'], ['5', '1.5', '1'], ['5', '100000001', '1'], ['5', '2e5', '1'],
  ['5', '200000', ''], ['5', '200000', '0'], ['5', '200000', '33'], ['5', '200000', '1.5'],
])('sends nothing for "%s" USD, "%s" tokens and "%s" Builds', async (usd, tokens, builds) => {
  const postMessage = offer();
  open({ confluxorLimits: { postMessage } });
  const save = await fill(usd, tokens, builds);
  fireEvent.click(save);
  expect(fireEvent.submit(save.form!)).toBe(false);
  expect(postMessage).not.toHaveBeenCalled();
  expect(screen.getAllByRole('alert').length).toBeGreaterThan(0);
});

it('cannot send twice while the window asks or after it saved', async () => {
  let finish!: (value: unknown) => void;
  const postMessage = offer().mockReturnValue(new Promise(resolve => { finish = resolve; }));
  open({ confluxorLimits: { postMessage } });
  const save = await fill('5', '200000', '1');
  fireEvent.click(save);
  fireEvent.submit(save.form!);
  finish(true);
  await screen.findByText('Limits saved.');
  expect(screen.queryByRole('button', { name: 'Save limits' })).toBeNull();
  expect(postMessage).toHaveBeenCalledOnce();
});

it('sends no second request when the page content is read again', async () => {
  let finish!: (value: unknown) => void;
  const postMessage = offer().mockReturnValue(new Promise(resolve => { finish = resolve; }));
  open({ confluxorLimits: { postMessage } });
  const first = await fill('5', '200000', '1');
  fireEvent.click(first);
  fireEvent.click(screen.getByRole('button', { name: 'Check setup again' }));
  const again = await fill('1', '1', '1');
  expect(again).not.toBe(first);
  expect((again.closest('fieldset') as HTMLFieldSetElement).disabled).toBe(true);
  fireEvent.submit(again.form!);
  finish(true);
  await screen.findByText('Limits saved.');
  fireEvent.click(screen.getByRole('button', { name: 'Check setup again' }));
  await screen.findByText('Limits saved.');
  expect(postMessage).toHaveBeenCalledOnce();
});

it('says that the limits are saved when the window stops offering them first', async () => {
  const handlers = { confluxorLimits: { postMessage: vi.fn(async () => {
    Reflect.deleteProperty((window as unknown as { webkit: { messageHandlers: object } }).webkit.messageHandlers, 'confluxorLimits');
  }) } };
  open(handlers);
  fireEvent.click(await fill('5', '200000', '1'));
  await screen.findByText('Limits saved.');
});

it('can try again when the window fails at once', async () => {
  const postMessage = offer().mockImplementation(() => { throw new Error('closed'); });
  open({ confluxorLimits: { postMessage } });
  const save = await fill('5', '200000', '1');
  fireEvent.click(save);
  await screen.findByText('Limits were not saved.');
  expect((save.closest('fieldset') as HTMLFieldSetElement).disabled).toBe(false);
});

it('says that nothing was saved when the window refuses, and keeps the entries', async () => {
  const postMessage = offer().mockRejectedValue(new Error('cancelled'));
  open({ confluxorLimits: { postMessage } });
  const save = await fill('5', '200000', '1');
  fireEvent.click(save);
  expect((await screen.findByText('Limits were not saved.')).getAttribute('role')).toBe('alert');
  expect((screen.getByLabelText(fields.usd) as HTMLInputElement).value).toBe('5');
  fireEvent.click(save);
  expect(postMessage).toHaveBeenCalledTimes(2);
});

it('offers no limits when the window does not', async () => {
  open({});
  await screen.findByRole('list', { name: 'Setup progress' });
  expect(screen.queryByRole('button', { name: 'Save limits' })).toBeNull();
});

it('offers no limits once engineering is set up', async () => {
  open({ confluxorLimits: { postMessage: offer() } }, true);
  await screen.findByText('Your personal workspace is ready on this Mac.');
  expect(within(document.body).queryByRole('button', { name: 'Save limits' })).toBeNull();
});
