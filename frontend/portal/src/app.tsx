import { projectPage } from './pages/project-page';
import { PracticeSetup } from './pages/practice-setup';
import { FirstLimits } from './pages/first-limits';
import { deferredPanel } from './pages/deferred-panel';
import { createContext, Suspense, useContext, useCallback, useEffect, useRef, useState, type MouseEvent, type ReactNode } from 'react';
import { accessDenied, ApiError, id, record, rows, scopedRequest, uuid, workspacePath } from './api';
import { accountSessionBridge, isLocalIdentityOrigin, localIdentityProfile, membership, principal, signIn, type Membership } from './auth';
import { createScope, DataScope } from './session';
import { href, modes, navigation, route, type Mode, type Route } from './routes';
import { Feedback, Heading, Panel } from './ui';
import { Icon } from './icons';
import {BillingAuthority,billingGrant} from './pages/billing-reconciliation';
import { useInstallation } from './pages/installation-access';
import { PersonalSetup } from './pages/personal-setup';
import { directoryPage } from './pages/workspace-directory';
import { ExceptionHistory } from './pages/exception-history';
import { PageBoundary } from './page-boundary';
import brandSymbol from '../../../web/brand/symbol-dark.svg?url&no-inline';

const InstallationAdministration = deferredPanel(panels => panels.InstallationAdministration);
const WorkspaceProviders = deferredPanel(panels => panels.WorkspaceProviders);
const WorkspaceDirectory = deferredPanel(panels => panels.WorkspaceDirectory);
const FirstProject = deferredPanel(panels => panels.FirstProject);
const WorkspaceSettings = deferredPanel(panels => panels.WorkspaceSettings);
const Engineer = deferredPanel(panels => panels.Engineer);
const Workspace = deferredPanel(panels => panels.default);
const WorkspaceProviderDelegations = deferredPanel(panels => panels.WorkspaceProviderDelegations);
const WorkspaceDelegatedPolicies = deferredPanel(panels => panels.WorkspaceDelegatedPolicies);
const Navigation = createContext<(url: string) => void>(() => undefined);
export const useNavigate = () => useContext(Navigation);
export function Link({ to, children, className, current }: { to: string; children: ReactNode; className?: string; current?: boolean }) {
  const navigate = useNavigate();
  function click(event: MouseEvent<HTMLAnchorElement>) {
    if (event.button !== 0 || event.metaKey || event.altKey || event.ctrlKey || event.shiftKey) return;
    event.preventDefault();
    navigate(to);
  }
  return <a href={to} onClick={click} className={className} aria-current={current ? 'page' : undefined}>{children}</a>;
}

function Shell({ current, children, allowed, actions, personal }: { current: Route; children: ReactNode; allowed: boolean; actions?: ReactNode; personal: boolean }) {
  const [theme, setTheme] = useState<'light' | 'dark'>('light');
  const [expanded, setExpanded] = useState(false);
  const lastRoute = useRef(current);
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);
  useEffect(() => {
    if (lastRoute.current !== current) document.getElementById('main-content')?.focus();
    lastRoute.current = current;
    document.title = (navigation[current.mode].find(item => item[0] === current.page)?.[1] ?? modes[current.mode]) + ' · Confluxor';
  }, [current]);
  return <div className="layout">
    <a className="skip" href="#main-content">Skip to content</a>
    <aside className="sidebar">
      <Link className="brand" to={personal ? href('user') : href(current.mode, current.workspace)}><img className="brand-mark" src={brandSymbol} alt="" width={32} height={32}/><span>Confluxor</span></Link>
      <div className="area-name">{personal ? 'Personal installation' : modes[current.mode]}</div>
      {!personal && <>
      <button type="button" className="mobile-nav" aria-controls="section-nav" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>Navigation</button>
      <nav id="section-nav" className={expanded ? 'expanded' : ''} aria-label={modes[current.mode]} onClick={() => setExpanded(false)}>
        {(allowed ? navigation[current.mode] : navigation[current.mode].slice(0, 1)).map(([page, name, icon]) =>
          <Link key={page} to={href(current.mode, current.workspace, page)} current={current.page === page}><Icon name={icon}/><span>{name}</span></Link>)}
      </nav>
      </>}
      <p className="sidebar-footer"><span className="small-dot" /> Confluxor management</p>
    </aside>
    <div className="body">
      <header className="toolbar">
        <div className="crumb">{personal ? 'Personal workspace' : <><Link to={href(current.mode, current.workspace)}>{modes[current.mode]}</Link><span aria-hidden="true">/</span><span>{navigation[current.mode].find(item => item[0] === current.page)?.[1] ?? 'Page'}</span></>}</div>
        <div className="toolbar-actions">
          {actions}
          <button type="button" className="quiet" onClick={() => setTheme(theme === 'light' ? 'dark' : 'light')}><Icon name="sun" /> {theme === 'light' ? 'Dark theme' : 'Light theme'}</button>
        </div>
      </header>
      <main id="main-content" tabIndex={-1}><PageBoundary resetKey={[current.mode,current.workspace,current.page,...current.args].join(':')}>{children}</PageBoundary></main>
    </div>
  </div>;
}

type User = { canReadIdentity:boolean; secret: string; principal: string | null; expires: number | null; life: AbortController };
function LocalHistory({ user, workspace }: { user: User; workspace: string }) {
  const [boundary] = useState(() => createScope(user.secret, workspace, () => undefined, user.life.signal));
  useEffect(() => () => boundary.dispose(), [boundary]);
  return <DataScope scope={boundary.scope}><ExceptionHistory workspace={workspace}/></DataScope>;
}

function LocalWorkspace({ user, expired, accountBacked, openEngineering }: {
  user: User; expired: () => void; accountBacked: boolean; openEngineering: (workspace: string) => void;
}) {
  const [state, setState] = useState<{ workspace?: string; name?: string; engineering?: boolean; hasProject?: boolean; projectsNotFound?: boolean; administrator?: boolean; personalCreation?: boolean; projectId?: string; error?: Error } | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [showHistory, setShowHistory] = useState(false);
  const onExpired = useRef(expired);
  useEffect(() => { onExpired.current = expired; }, [expired]);
  useEffect(() => {
    const controller = new AbortController();
    const signal = AbortSignal.any([controller.signal, user.life.signal]);
    const read = scopedRequest(user.secret, signal, () => onExpired.current());
    void read('/api/v1/session/workspaces?limit=50', directoryPage).then(async page => {
      const personal = page.personal;
      if (!personal) {
        setState({});
        return;
      }
      const grant = await read(workspacePath(personal) + '/membership', value => membership(value, personal, user.principal!));
      if (!grant.active) throw new ApiError(403, 'Your account no longer has access to this personal workspace.');
      const name = page.workspaces.find(entry => entry.workspace === grant.workspace)?.label;
      const engineering = accountBacked && await read('/api/v1/local-identity/engineering', value => record(value).available === true)
        .catch(error => {
          if (error instanceof ApiError && error.status === 404) return false;
          throw error;
        });
      // Readiness is informational: a service without this read leaves the step unknown instead of failing the page.
      let projectsNotFound = false;
      const projects = accountBacked && !engineering ? await read(workspacePath(personal) + '/projects?limit=50',
        value => projectPage(value, grant.workspace, user.principal!, undefined)).catch(error => {
          projectsNotFound = error instanceof ApiError && error.status === 404;
          return undefined;
        }) : undefined;
      if (!signal.aborted) setState({ workspace: grant.workspace, name: name !== grant.workspace ? name : undefined, engineering,
        hasProject: projects && projects.projects.length > 0, projectsNotFound, administrator: grant.administrator, personalCreation: projects?.personalCreationAllowed, projectId: projects?.projects[0]?.id });
    }).catch(error => {
      if (!signal.aborted) setState({ error: error instanceof Error ? error : new Error('The personal workspace could not be loaded.') });
    });
    return () => controller.abort();
  }, [attempt, user, accountBacked]);
  const reload = () => { setState(null); setAttempt(previous => previous + 1); };
  if (!state) return <Feedback pending />;
  if (state.error) return <><Heading title="Personal workspace unavailable"/><Feedback error={state.error}/>
    <button type="button" onClick={reload}>Try loading the workspace again</button></>;
  if (!state.workspace) return <><Heading title="Set up your personal workspace"/>
    <PersonalSetup local accountBacked={accountBacked} principal={user.principal!} lifetime={user.life.signal} open={reload}/></>;
  return <><Heading title={state.name ?? 'Personal workspace'} description="Your personal workspace is ready on this Mac."/>
    {!state.engineering &&
      <Panel title="Execution and funding"><p>{accountBacked
        ? 'To run engineering work, use Local Setup with a pinned catalog and approved member allowance and compute limits.'
        : 'No provider or funding is configured by local setup. You can leave both unset while exploring your workspace.'}</p>
        {accountBacked && <>
          <p>Local Setup is <code>local-setup.command</code> in the Confluxor folder. For a real provider an operator prepares these
            files first.</p>
          <ul aria-label="Setup progress">
            <li>Personal workspace: Done</li>
            <li>Project: {state.hasProject === undefined ? 'Could not be checked' : state.hasProject ? 'Done' : 'Not created yet'}</li>
            <li>Provider: Not set up for engineering</li>
            <li>Spending and compute limits: Not set up</li>
            <li>Engineering execution: Not set up</li>
          </ul>
          {state.projectsNotFound && <p>Project setup could not be read. Your access may have changed, or this start may not include
            project setup. Select Check setup again. If this stays, ask whoever started this installation to check how it was started.</p>}
          {state.hasProject !== undefined && <p>Next step: {state.hasProject ? 'set up engineering execution' : 'create a project'}.</p>}
          <PracticeSetup workspace={state.workspace} project={state.projectId}>
            <button type="button" onClick={reload}>Check setup again</button>
          </PracticeSetup>
          <FirstLimits workspace={state.workspace} lifetime={user.life.signal}/>
        </>}</Panel>}
    {state.hasProject === false && <Suspense fallback={<Feedback pending/>}><FirstProject secret={user.secret} lifetime={user.life.signal}
      workspace={state.workspace} principal={user.principal!} administrator={state.administrator === true}
      personalCreationAllowed={state.personalCreation === true} expired={expired} created={reload}/></Suspense>}
    <div className="actions pair">
      {state.engineering && <button type="button" className="primary" onClick={() => openEngineering(state.workspace!)}>Open engineering workspace</button>}
      <button type="button" aria-expanded={showHistory} onClick={() => setShowHistory(!showHistory)}>{showHistory ? 'Hide restricted history' : 'Review restricted history'}</button>
    </div>
    {showHistory && <LocalHistory user={user} workspace={state.workspace}/>}
  </>;
}
function Directory({ user, open, expired }: { user: User; open: (workspace: string) => void; expired: () => void }) {
  const [directory] = useState(() => createScope(user.secret, '', expired, user.life.signal));
  return <DataScope scope={directory.scope}><WorkspaceDirectory open={open}/></DataScope>;
}
function Portal({ current }: { current: Route }) {
  const [user, setUser] = useState<User | null>(null);
  const [known, setKnown] = useState<string[]>([]);
  const [personalEngineering, setPersonalEngineering] = useState<string>();
  const [accountBacked, setAccountBacked] = useState(false);
  const [native, setNative] = useState<boolean | null>(() => isLocalIdentityOrigin() ? null : false);
  const installation = useInstallation(native === false || accountBacked ? user : null);
  const [profileFailure, setProfileFailure] = useState(false);
  const [profileAttempt, setProfileAttempt] = useState(0);
  const [login, setLogin] = useState<{ busy: boolean; error?: Error }>({ busy: false });
  const [activeGrant, setActiveGrant] = useState<{ workspace: string; mode: Mode; admin: boolean } | null>(null);
  const holder = useRef<AbortController | null>(null);
  const revoke = useRef<(() => Promise<void>) | undefined>(undefined);
  const navigate = useNavigate();
  const [target, setTarget] = useState('');
  const [scopeIdentity, setScopeIdentity] = useState({ mode: current.mode, workspace: current.workspace });
  if (scopeIdentity.mode !== current.mode || scopeIdentity.workspace !== current.workspace) {
    setScopeIdentity({ mode: current.mode, workspace: current.workspace });
    setActiveGrant(null);
    setTarget('');
  }
  const logout = useCallback((message?: string) => {
    holder.current?.abort();
    holder.current = null;
    void revoke.current?.();
    revoke.current = undefined;
    setKnown([]);
    setPersonalEngineering(undefined);
    setActiveGrant(null);
    setTarget('');
    setUser(null);
    setLogin({ busy: false, error: message ? new Error(message) : undefined });
  }, []);
  useEffect(() => {
    if (!isLocalIdentityOrigin()) return;
    const profile = new AbortController();
    void localIdentityProfile(profile.signal).then(value => {
      if (!profile.signal.aborted) {
        setNative(value !== null);
        setAccountBacked(value === 'account');
      }
    }).catch(() => {
      if (!profile.signal.aborted) setProfileFailure(true);
    });
    return () => profile.abort();
  }, [profileAttempt]);
  useEffect(() => {
    const discard = () => logout();
    window.addEventListener('pagehide', discard);
    return () => { holder.current?.abort(); void revoke.current?.(); window.removeEventListener('pagehide', discard); };
  }, []);
  useEffect(() => {
    if (!user?.expires) return;
    const expiration = setTimeout(() => logout(accountBacked ? undefined : 'Session expired. Sign in again.'), Math.max(0, user.expires - Date.now()));
    return () => clearTimeout(expiration);
  }, [user, accountBacked, logout]);
  const authenticate = useCallback(async () => {
    if (native === null || holder.current && !holder.current.signal.aborted || accountBacked && !accountSessionBridge()) return;
    const life = new AbortController();
    holder.current = life;
    setLogin({ busy: true });
    try {
      const result = await signIn(life.signal, 'session', native);
      if (life.signal.aborted) { void result.revoke?.(); return; }
      revoke.current = result.revoke;
      const account = result.canReadIdentity ? await scopedRequest(result.secret, life.signal, () => undefined)('/api/v1/identity', principal) : null;
      if (life.signal.aborted) return;
      setUser({ ...result, principal: account, life });
      setLogin({ busy: false });
    } catch (error) {
      if (!life.signal.aborted) logout(error instanceof Error ? error.message : 'Sign-in unavailable.');
    }
  }, [native, accountBacked, logout]);
  useEffect(() => {
    if (accountBacked && !user && !login.busy && !login.error) void authenticate();
  }, [accountBacked, user, login.busy, login.error, authenticate]);

  const currentGrant = activeGrant?.workspace === current.workspace && activeGrant.mode === current.mode ? activeGrant : null;
  const allowed = !!(user && currentGrant && (current.mode === 'user' || currentGrant.admin));
  const shortcuts = user && known.length > 1 && <label className="workspace-picker">Workspace<select value={current.workspace} onChange={event => navigate(href(current.mode, event.target.value))}>
    <option value="">Choose a workspace</option>
    {known.map(item => <option key={item} value={item}>{item.slice(0, 8)}…</option>)}
  </select></label>;
  const managedPersonal = native === true && accountBacked && !!personalEngineering && !!installation;
  const engineeringActive = native === true && !!user && !!personalEngineering &&
    current.workspace === personalEngineering && (current.mode === 'user' || managedPersonal);
  const personalAdministration = managedPersonal && current.mode === 'admin' && !current.workspace;
  return <Shell current={current} personal={native === true && !engineeringActive && !personalAdministration} allowed={allowed} actions={<>{engineeringActive && <>
    <Link to={href('user')}>Personal workspace</Link>
    {!accountBacked && <button type="button" onClick={() => logout()}>Sign out</button>}
  </>}{managedPersonal && <>
      {!personalAdministration && <Link to={href('admin')}>Installation administration</Link>}
      {engineeringActive && current.mode === 'user' && currentGrant?.admin &&
        <Link to={href('admin', current.workspace)}>Admin mode</Link>}
      {(personalAdministration || current.mode === 'admin') &&
        <Link to={href('user', personalEngineering)}>Engineering workspace</Link>}
    </>}{!native && <>{shortcuts}
      {installation && (current.workspace || current.mode !== 'admin') && <Link to={href('admin')}>Installation administration</Link>}
      {user && current.workspace && <Link to={href(current.mode)}>Switch workspace</Link>}
      {user && current.mode === 'admin' && <Link to={href('user', current.workspace)}>User mode</Link>}
      {user && current.mode === 'user' && currentGrant?.admin && <Link to={href('admin', current.workspace)}>Admin mode</Link>}</>}
      {user && !accountBacked && <button type="button" className="quiet" onClick={() => logout()}>Sign out</button>}</>}>
    {!user && accountBacked ? <div className="sign-in"><Heading title="Personal installation"/>
      {!accountSessionBridge() ? <p>Open the personal portal from Local Setup to use this Mac’s protected session.</p> :
        <><Feedback error={login.error} pending={!login.error}/>
        {login.error && <button type="button" onClick={() => void authenticate()}>Retry connection</button>}</>}
    </div> : !user ? <div className="sign-in"><Heading title="Sign in to Confluxor" description={native ? "macOS will ask you to confirm your identity on this Mac." : "Use the identity provider configured for this installation."} />
      <Panel title="Confluxor sign-in"><Feedback error={profileFailure ? new Error('The local identity service could not be verified. Check Local status in the Confluxor setup helper, then retry.') : login.error} pending={login.busy || native === null && !profileFailure} />
        {profileFailure ? <button type="button" onClick={() => { setProfileFailure(false); setProfileAttempt(previous => previous + 1); }}>Retry identity check</button> :
          <button className="primary" type="button" disabled={login.busy || native === null} onClick={() => void authenticate()}>Sign in</button>}
        {login.busy && <button type="button" onClick={() => logout()}>Cancel sign-in</button>}</Panel>
    </div> : personalAdministration && installation ? <Suspense fallback={<Feedback pending/>}>
      <InstallationAdministration access={installation}/>
    </Suspense> : native && !engineeringActive ? <LocalWorkspace user={user} accountBacked={accountBacked} expired={() =>
      logout(accountBacked ? undefined : 'This Mac’s session is no longer valid. Sign in with your Mac account to reopen your personal workspace.')} openEngineering={workspace => { setPersonalEngineering(workspace); navigate(href('user', workspace)); }}/> :
      !current.workspace ? <><Heading title="Choose a workspace" description="Select a workspace or enter its ID." />
      <Suspense fallback={<Feedback pending/>}>{current.mode === 'admin' && installation && <InstallationAdministration access={installation}/>}
      {user.canReadIdentity && user.principal && <PersonalSetup key={user.principal} principal={user.principal} lifetime={user.life.signal} open={workspace => navigate(href(current.mode, workspace))}/>}
      <Directory user={user} open={workspace => navigate(href(current.mode, workspace))} expired={() => logout('Session expired or credentials rejected. Sign in again.')}/></Suspense>
      <Panel title="Open workspace"><form className="stack narrow" onSubmit={event => { event.preventDefault(); if (uuid(target.trim())) navigate(href(current.mode, id(target.trim()))); }}>
        <label>Workspace ID<input value={target} onChange={event => setTarget(event.target.value)} required maxLength={36} autoComplete="off" spellCheck={false}/></label>
        <button className="primary" disabled={!uuid(target.trim())}>Open workspace</button>
      </form></Panel></> :
      <BillingAuthority.Provider value={current.mode==='admin' && installation?.grants.has(billingGrant)?installation.boundary.scope:null}><MembershipGate key={current.mode + ':' + current.workspace} user={user} current={current} onExpired={() => logout(accountBacked ? undefined : 'Session expired or credentials rejected. Sign in again.')} onGrant={grant => {
        setActiveGrant(grant.active ? { workspace: grant.workspace, mode: current.mode, admin: grant.administrator } : null);
        setKnown(previous => previous.includes(grant.workspace) ? previous : [...previous, grant.workspace]);
      }} onDenied={() => {
        setActiveGrant(null);
        setKnown(previous => previous.filter(item => item !== current.workspace));
      }} /></BillingAuthority.Provider>}
  </Shell>;
}

function MembershipGate({ user, current, onExpired, onGrant, onDenied }: { user: User; current: Route; onExpired: () => void; onGrant: (grant: Membership) => void; onDenied: () => void }) {
  const [authority, setAuthority] = useState<Membership | null>(null);
  const [boundary, setBoundary] = useState<ReturnType<typeof createScope> | null>(null);
  const [error, setError] = useState<Error>();
  const [reload, setReload] = useState(0);
  const callbacks = useRef({ onExpired, onGrant, onDenied });
  useEffect(() => { callbacks.current = { onExpired, onGrant, onDenied }; }, [onExpired, onGrant, onDenied]);
  const { mode, workspace } = current;
  useEffect(() => {
    const controller = new AbortController();
    const signal = AbortSignal.any([controller.signal, user.life.signal]);
    const read = scopedRequest(user.secret, signal, () => callbacks.current.onExpired());
    const checkAdmin = scopedRequest(user.secret, signal, () => undefined);
    let existing: Membership | null = null;
    let active: ReturnType<typeof createScope> | null = null;
    let pending: Promise<void> | null = null;
    const verify = (): Promise<void> => {
      if (pending) return pending;
      pending = (async () => {
        try {
          let grant = await read(workspacePath(workspace) + '/membership', value => {
            const member = record(value);
            const verifiedPrincipal = user.principal ?? principal({ principalId: member.principal ?? null });
            const grant = membership(member, workspace, verifiedPrincipal);
            user.principal = grant.principal;
            return grant;
          });
          if (mode === 'admin' && grant.active && grant.administrator) {
            try {
              await checkAdmin(workspacePath(workspace) + '/members?limit=1', rows);
            } catch (reason) {
              if (!accessDenied(reason)) throw reason;
              grant = { ...grant, administrator: false };
            }
          }
          signal.throwIfAborted();
          if (existing?.revision === grant.revision && existing.active === grant.active && existing.administrator === grant.administrator) return;
          active?.dispose();
          active = createScope(user.secret, workspace, () => callbacks.current.onExpired(), signal);
          active.scope.verify = verify;
          existing = grant;
          setAuthority(grant);
          setBoundary(active);
          setError(undefined);
          callbacks.current.onGrant(grant);
        } catch (reason) {
          if (!signal.aborted) {
            active?.dispose();
            active = existing = null;
            setBoundary(null);
            setAuthority(null);
            setError(reason instanceof Error ? reason : new Error('Membership could not be revalidated.'));
            callbacks.current.onDenied();
          }
          throw reason;
        } finally { pending = null; }
      })();
      return pending;
    };
    const revalidate = () => { if (!document.hidden) void verify().catch(() => undefined); };
    const interval = setInterval(revalidate, 60_000);
    window.addEventListener('focus', revalidate);
    document.addEventListener('visibilitychange', revalidate);
    revalidate();
    return () => {
      controller.abort();
      active?.dispose();
      clearInterval(interval);
      window.removeEventListener('focus', revalidate);
      document.removeEventListener('visibilitychange', revalidate);
    };
  }, [mode, workspace, user, reload]);

  if (error) return <><Heading title="Workspace unavailable" /><Feedback error={error} /><button type="button" onClick={() => { setError(undefined); setReload(count => count + 1); }}>Recheck membership</button></>;
  if (!authority || !boundary) return <Feedback pending />;
  if (!authority.active) return <><Heading title="Workspace invitation" /><Panel title="Accept membership">
    <p>Current invitation revision {authority.revision}</p><button type="button" className="primary" onClick={async event => {
      event.currentTarget.disabled = true;
      try {
        await boundary.scope.request(workspacePath(workspace) + '/invitations/accept?revision=' + authority.revision, () => null, { method: 'POST' });
        await boundary.scope.verify?.();
      } catch (reason) { setError(reason instanceof Error ? reason : new ApiError(0)); }
    }}>Accept invitation</button></Panel></>;
  if (current.mode === 'admin' && !authority.administrator)
    return <><Heading title="Workspace administration denied" description="This workspace requires current administrator membership and API access." /></>;
  return <DataScope key={boundary.scope.generation} scope={boundary.scope}><Suspense fallback={<Feedback pending />}>
    {current.mode === 'admin' ? <Workspace route={current} principal={authority.principal} /> : <Engineer route={current} principal={authority.principal} />}
    {current.page === 'overview' && current.mode==='admin' && authority.administrator && <WorkspaceProviders key={workspace} workspace={workspace}/>}
    {current.page === 'overview' && <WorkspaceSettings workspace={workspace} administrator={current.mode==='admin' && authority.administrator}/>}
    {current.page === 'overview' && <WorkspaceDelegatedPolicies workspace={workspace} administrator={current.mode==='admin' && authority.administrator}/>}
    {current.page === 'overview' && <WorkspaceProviderDelegations workspace={workspace} actor={authority.principal}
      lifetime={user.life.signal} administrator={current.mode==='admin' && authority.administrator}/>}
  </Suspense></DataScope>;
}

export function App() {
  const [current, setCurrent] = useState(() => route(new URL(location.href)));
  useEffect(() => {
    const pop = () => {
      const next = route(new URL(location.href));
      const canonical = href(next.mode, next.workspace, next.page, ...next.args);
      if (location.pathname !== canonical) history.replaceState(null, '', canonical);
      setCurrent(previous => href(previous.mode, previous.workspace, previous.page, ...previous.args) === canonical ? previous : next);
    };
    pop();
    addEventListener('popstate', pop);
    return () => removeEventListener('popstate', pop);
  }, []);
  function navigate(url: string) {
    if (location.pathname !== url) history.pushState(null, '', url);
    setCurrent(route(new URL(location.href)));
    window.scrollTo(0, 0);
  }
  return <Navigation.Provider value={navigate}><Portal current={current} /></Navigation.Provider>;
}
