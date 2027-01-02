import { createHash } from 'node:crypto';
import { readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { basename, join, relative } from 'node:path';
import ts from 'typescript';

const source = new URL('../src/', import.meta.url).pathname;
const target = new URL('../../../docs/frontend/v06.1/control-inventory.json', import.meta.url);
const inventory = new URL('../../../docs/frontend/v06.1/acceptance.json', import.meta.url);
const interactive = new Set(['a','input','select','textarea','button','Link','Confirm','Refresh','summary']);
const bindings = {
  LocalWorkspace:['auth.session','workspace.personal-setup','local.exception-history'],
  PracticeSetup:['workspace.personal-setup'], FirstLimits:['workspace.personal-setup'], Box:['workspace.personal-setup'], Level:['workspace.personal-setup'], Pager:['navigation.shared'],
  ChoicePages:['engineer.intent-record'], EngineeringIntent:['engineer.intent-record'], IntentForm:['engineer.intent-record'],
  IntentBuild:['engineer.intent-build'], ExceptionHistory:['local.exception-history'],
  Projects:['workspace.projects'], CreateProject:['workspace.projects'], ProjectMembers:['workspace.project-members'],
  CodeProfiles:['workspace.code-profiles'], PageButtons:['workspace.project-members','workspace.code-profiles'],
  Link:['navigation.shared'], Shell:['navigation.shared'], Portal:['auth.pkce','auth.session','workspace.select','navigation.shared','auth.mode-switch','platform.installation-health','platform.installation-configuration'],
  WorkspaceDelegatedPolicies:['workspace.delegated-policies'], RoutingRestrictions:['workspace.delegated-policies'],
  GovernanceEvidence:['workspace.delegated-policies'], GovernanceAdministration:['workspace.delegated-policies'],
  WorkspaceProviderDelegations:['workspace.provider-delegation'], DelegationAdmin:['workspace.provider-delegation'],
  TeamWorkspaceCreation:['platform.team-workspace-create'],
  InstallationFundingAllocations:['platform.funding-allocations'], AllocationActions:['platform.funding-allocations'],
  FundingCeiling:['platform.finance-ceiling'], PersonalBuildCapacity:['platform.installation-finance'],
  EngineeringGenerations:['platform.engineering-generations'], GenerationSelection:['platform.engineering-generations'],
  ConfigurationLifecycle:['platform.managed-configuration-lifecycle'], ManagedActions:['platform.managed-configuration-lifecycle'],
  InstallationMaintenance:['platform.managed-configuration-lifecycle'], MaintenanceActions:['platform.managed-configuration-lifecycle'],
  ProfileActions:['platform.telemetry-profiles'],
  EngineeringRouting:['platform.engineering-routing','platform.engineering-execution'], RoutingActions:['platform.engineering-routing','platform.engineering-execution'],
  RecoveryReceiptLookup:['platform.recovery-receipt'],
  ProviderRegistration:['platform.provider-registration'], RegistrationActions:['platform.provider-registration'],
  ProviderSignIn:['platform.provider-sign-in'], SignInActions:['platform.provider-sign-in'],
  ProviderModelQualification:['platform.model-qualification'], ProviderModels:['platform.model-discovery'], ProviderConfiguration:['platform.provider-configuration'], InstallationInputLimitEditor:['platform.provider-configuration'], Profiles:['platform.provider-configuration'],
  RuntimeHistory:['platform.runtime'], InstallationQueue:['platform.queue'], InstallationTrust:['platform.trust'], InstallationIncidents:['platform.incidents'],
  CredentialReferences:['platform.credential-references'], CredentialDetail:['platform.credential-references'],
  WorkspaceProviders:['workspace.provider-eligibility'], ProviderRestriction:['workspace.provider-eligibility'], WorkspaceName:['workspace.name-managed'],
  PersonalProviderEvidence:['engineer.personal-provider-evidence'], PersonalCases:['engineer.personal-unresolved'],
  PersonalGovernance:['engineer.personal-governance'],
  InstallationInfrastructure:['platform.installation-infrastructure'], FoundationalRules:['platform.installation-governance'], InstallationGovernance:['platform.installation-governance'], InstallationFinance:['platform.installation-finance'], ConfigurationPlan:['platform.configuration-plan'], PersonalSetup:['workspace.personal-setup'], WorkspaceSettings:['workspace.settings-read'], WorkspaceDirectory:['workspace.select'], MembershipGate:['workspace.accept','workspace.select','auth.session','auth.mode-switch'],
  PageBoundary:['auth.session'], Identifier:['navigation.shared'], Table:['navigation.shared'], Confirm:['navigation.shared'], Refresh:['navigation.shared'],
  Series:['platform.runtime','engineer.cost','workspace.quality','report.weekly'],
  Paged:['engineer.task-list','engineer.runs','workspace.backlog','workspace.sources','workspace.mapping','workspace.recovery','workspace.members'],
  DateWindow:['workspace.execution','workspace.provider','workspace.funds','workspace.member-usage','engineer.cost','workspace.quality'],
  PlatformOverview:['platform.ready','platform.runtime'], Infrastructure:['platform.runtime'], Queue:['api-only.machine-queue'],
  PlatformProviders:['platform.provider-observe'], Trust:['platform.trust'], PlatformIncidents:['api-only.machine-queue'],
  ConfigurationSection:['admin.setup-guide','blocked.global-provider'], Platform:['api-only.raw-metrics'],
  Task:['engineer.task-detail'], StartRun:['engineer.start-analyze','engineer.start-assist','engineer.start-build'],
  Run:['engineer.personal-incidents','engineer.run-actions','engineer.stage-evidence','engineer.review','engineer.runs'], RunList:['engineer.runs'],
  RunHistory:['engineer.runs'], RunSearch:['engineer.runs'], TaskList:['engineer.task-list','workspace.backlog'], ClarificationForm:['engineer.clarification'],
  Clarifications:['engineer.clarification'],
  CandidateReview:['engineer.review','engineer.draft-approve','engineer.draft-publish','engineer.draft-reconcile'],
  StageGraph:['engineer.stage-evidence'], Investigation:['engineer.stage-evidence'],
  Finance:['engineer.cost','workspace.funds'], Usage:['engineer.cost','workspace.member-usage','workspace.funds'],
  WeeklyReports:['report.weekly'], OutcomeEditor:['engineer.reviewed-outcome'], OutcomeForm:['engineer.reviewed-outcome'],
  Members:['workspace.members','workspace.member-invitation'], MemberActions:['workspace.member-role','workspace.member-disabled','workspace.member-invitation'],
  Credit:['workspace.credit'], Incidents:['workspace.incidents'], IncidentDetail:['workspace.incidents'], Policies:['workspace.policy'],
  PolicyForm:['workspace.policy'], Recovery:['workspace.recovery','workspace.billing-reconciliation'], Sources:['workspace.sources'], SourceDetails:['workspace.sources','workspace.mapping'],
  Comparisons:['workspace.provider'], Quality:['workspace.quality','report.weekly'], Assignment:['workspace.assignment'],
  FundingAllowance:['workspace.funds'], Workspace:['workspace.backlog'],
};
const capabilities = new Map(JSON.parse(readFileSync(inventory)).capabilities.map(item => [item.id,item]));
const ordinals = new Map();
const controls = [];
for (const file of readdirSync(source,{recursive:true}).filter(name => name.endsWith('.tsx')).sort()) {
  const path = join(source,file);
  const root = ts.createSourceFile(file,readFileSync(path,'utf8'),ts.ScriptTarget.Latest,true,ts.ScriptKind.TSX);
  ts.forEachChild(root,function walk(node) {
    if ((ts.isJsxOpeningElement(node) || ts.isJsxSelfClosingElement(node)) && interactive.has(node.tagName.getText(root))) {
      const tag = node.tagName.getText(root);
      let name = '';
      for (let parent=node.parent;parent;parent=parent.parent) {
        if ((ts.isFunctionDeclaration(parent) || ts.isClassDeclaration(parent)) && parent.name) {
          name = parent.name.getText(root);
          break;
        }
      }
      const location = relative(source,path);
      const possible = name === 'Overview' ? (basename(file)==='workspace.tsx' ? ['workspace.execution'] : ['engineer.task-list','engineer.runs','engineer.cost']) :
        name === 'RecordPanel' || name === 'DetailsSections' ? ['navigation.shared','engineer.stage-evidence'] : bindings[name] ?? [];
      const signature = node.getText(root).replace(/\s+/g,' ').slice(0,150);
      const identity = createHash('sha256').update(location+' '+name+' '+signature).digest('hex').slice(0,12);
      const count = (ordinals.get(identity) ?? 0) + 1;
      ordinals.set(identity,count);
      const mapped = possible.map(id => capabilities.get(id)).filter(Boolean);
      controls.push({id:identity+'-'+count, component:name, source:location,
        line:root.getLineAndCharacterOfPosition(node.getStart(root)).line+1, element:tag,
        labelHint:signature, capabilityIds:possible, authoredScenarios:[...new Set(mapped.map(item => item.automatedTest).filter(Boolean))],
        verification: file === 'pages/platform.tsx' ? 'retained component pending canonical installation authority' : 'control-level execution pending'});
    }
    ts.forEachChild(node,walk);
  });
}
const canonical = JSON.stringify({schemaVersion:1,scope:'Rendered JSX control templates and associated capability scenarios',controls},null,2)+'\n';
if (process.argv.includes('--check')) {
  if (readFileSync(target,'utf8') !== canonical || controls.some(control => !control.capabilityIds.length)) {
    console.error('Control inventory differs or has unmapped templates.');
    process.exitCode = 1;
  }
} else if (controls.some(control => !control.capabilityIds.length || !control.authoredScenarios.length)) {
  console.error('Every generated control requires a capability and an authored scenario.');
  process.exitCode = 1;
} else writeFileSync(target,canonical);
console.log('Indexed frontend control templates: '+controls.length);
