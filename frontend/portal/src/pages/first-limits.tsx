import { useEffect, useState, type FormEvent } from 'react';
import { Field } from '../ui';

type Limits = { version: 1; workspace: string; memberUsd: string; outputTokens: number; concurrentBuilds: number };
// The native window provides this handler only while the profile has no limits. It asks the owner, then writes them.
const native = () => (window as unknown as {
  webkit?: { messageHandlers?: { confluxorLimits?: { postMessage: (limits: Limits) => Promise<unknown> } } };
}).webkit?.messageHandlers?.confluxorLimits;

// Bounds that the provisioning file accepts. USD stays text, so no amount is rounded on the way.
const inputs = [
  ['Spending limit (USD)', 'Enter 0 or more, like 25.50', /^(0|[1-9]\d{0,11})(\.\d{1,6})?$/],
  ['Output tokens', 'Enter 1 to 100000000', /^([1-9]\d{0,7}|10{8})$/],
  ['Builds at the same time', 'Enter 1 to 32', /^([1-9]|[12]\d|3[0-2])$/],
] as const;

// Open and saved requests of each signed-in session, by workspace. Kept outside the form, so that a reload of the page
// content cannot start a second request. Another workspace or a new session gets a new form without one.
type Requests = Map<string, Promise<unknown>>;
const sessions = new WeakMap<AbortSignal, { id: number; requests: Requests }>();
let count = 0;

export function FirstLimits({ workspace, lifetime }: { workspace: string; lifetime: AbortSignal }) {
  let session = sessions.get(lifetime);
  if (!session) sessions.set(lifetime, session = { id: ++count, requests: new Map() });
  return <LimitsForm key={session.id + workspace} workspace={workspace} requests={session.requests}/>;
}

function LimitsForm({ workspace, requests }: { workspace: string; requests: Requests }) {
  const [values, setValues] = useState(['', '', '']);
  const [state, setState] = useState<'invalid' | 'asking' | 'saved' | 'refused' | undefined>(requests.has(workspace) ? 'asking' : undefined);
  const errors = inputs.map(([, hint, valid], index) => valid.test(values[index]!) ? undefined : hint);
  async function follow() {
    try {
      await requests.get(workspace);
      setState('saved');
    } catch {
      requests.delete(workspace);
      setState('refused');
    }
  }
  useEffect(() => { if (requests.has(workspace)) void follow(); }, []);
  function save(event: FormEvent) {
    event.preventDefault();
    if (requests.has(workspace)) return;
    if (errors.some(Boolean)) return setState('invalid');
    setState('asking');
    requests.set(workspace, (async () => native()!.postMessage({
      version: 1, workspace, memberUsd: values[0]!, outputTokens: +values[1]!, concurrentBuilds: +values[2]!,
    }))());
    void follow();
  }
  if (state === 'saved') return <p role="status">Limits saved.</p>;
  if (!native()) return null;
  return <form noValidate onSubmit={save}><fieldset className="stack form" disabled={state === 'asking'}>
    <p>Spending and compute limits. Saving starts nothing.</p>
    {inputs.map(([label, hint], index) => <Field key={label} label={label} error={errors[index]} force={state === 'invalid'}>
      <input placeholder={hint} value={values[index]} onChange={event => setValues(values.with(index, event.target.value.trim()))}/>
    </Field>)}
    <div className="actions"><button type="submit">Save limits</button></div>
    {state === 'refused' && <p role="alert">Limits were not saved.</p>}
  </fieldset></form>;
}
