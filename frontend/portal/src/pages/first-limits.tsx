import { useState, type FormEvent } from 'react';
import { Field } from '../ui';

type Limits = { version: 1; workspace: string; memberUsd: string; outputTokens: number; concurrentBuilds: number };
// The native window provides this handler only while the profile has no limits. It asks the owner, then writes them.
const native = () => (window as unknown as {
  webkit?: { messageHandlers?: { confluxorLimits?: { postMessage: (limits: Limits) => Promise<unknown> } } };
}).webkit?.messageHandlers?.confluxorLimits;

// The same bounds as the provisioning file. USD stays text, so no amount is rounded on the way.
const inputs = [
  ['Spending limit (USD)', 'Enter 0 or more, like 25.50', /^(0|[1-9]\d{0,11})(\.\d{1,6})?$/],
  ['Output tokens', 'Enter 1 to 100000000', /^([1-9]\d{0,7}|10{8})$/],
  ['Builds at the same time', 'Enter 1 to 32', /^([1-9]|[12]\d|3[0-2])$/],
] as const;

export function FirstLimits({ workspace }: { workspace: string }) {
  const [values, setValues] = useState(['', '', '']);
  const [state, setState] = useState<'invalid' | 'asking' | 'saved' | 'refused'>();
  const errors = inputs.map(([, hint, valid], index) => valid.test(values[index]!) ? undefined : hint);
  function save(event: FormEvent) {
    event.preventDefault();
    if (state === 'asking') return;
    if (errors.some(Boolean)) return setState('invalid');
    setState('asking');
    native()!.postMessage({ version: 1, workspace, memberUsd: values[0]!, outputTokens: +values[1]!, concurrentBuilds: +values[2]! })
      .then(() => setState('saved'), () => setState('refused'));
  }
  if (!native()) return null;
  if (state === 'saved') return <p role="status">Limits saved.</p>;
  return <form className="stack form" noValidate onSubmit={save}>
    <p>Spending and compute limits. Saving starts nothing.</p>
    {inputs.map(([label, hint], index) => <Field key={label} label={label} error={errors[index]} force={state === 'invalid'}>
      <input placeholder={hint} value={values[index]} onChange={event => setValues(values.with(index, event.target.value))}/>
    </Field>)}
    <button type="submit" disabled={state === 'asking'}>Save limits</button>
    {state === 'refused' && <p role="alert">Limits were not saved.</p>}
  </form>;
}
