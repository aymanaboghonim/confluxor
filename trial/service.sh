#!/bin/bash
# Trial only. Installs the local service as the product does, then checks whether a shell setting reaches it.
set -uo pipefail
export CONFLUXOR_CHATGPT_OAUTH_CRL_DOWNLOAD=enabled
rel="$RUNNER_TEMP/release"; probe="$RUNNER_TEMP/probe"
echo "== shell"; "$probe/Confluxor.Workflows.Tests" service
echo "== install and start, with the setting exported in this shell"
dotnet "$rel/host/ConfluxorHost.dll" local prepare; echo "prepare exit $?"
dotnet "$rel/host/ConfluxorHost.dll" local start; echo "start exit $?"
label=org.confluxor.local.management; domain="gui/$(id -u)"
plist="$(find "$HOME/.confluxor-local" -name "$label.plist" 2>/dev/null | head -1)"
echo "== service plist: ${plist:-missing}"
[ -n "$plist" ] || { cat "$HOME"/.confluxor-local/profile/*.log 2>/dev/null | tail -30; exit 1; }
/usr/libexec/PlistBuddy -c "Print :EnvironmentVariables" "$plist" | grep -c CONFLUXOR_MANAGEMENT_
echo "setting lines in plist: $(grep -c CRL_DOWNLOAD "$plist")"
launchctl print "$domain/$label" > "$RUNNER_TEMP/print.txt"
grep -E '^\s*(state|pid) = ' "$RUNNER_TEMP/print.txt" | head -2
pid="$(awk '$1=="pid"{print $3; exit}' "$RUNNER_TEMP/print.txt")"
if [ -n "$pid" ]; then
  env_line="$(ps eww -o command= -p "$pid")"
  echo "running service: $(echo "$env_line" | grep -o 'CONFLUXOR_MANAGEMENT_[A-Z_]*=' | wc -l | tr -d ' ') management variables, setting present: $(echo "$env_line" | grep -c CRL_DOWNLOAD)"
fi
run_as_service() { # $1 name, $2 "with" or "without"
  copy="$RUNNER_TEMP/$1.plist"; cp "$plist" "$copy"
  pb() { /usr/libexec/PlistBuddy -c "$1" "$copy"; }
  pb "Set :Label trial.$1"; pb "Delete :ProgramArguments"; pb "Add :ProgramArguments array"
  pb "Add :ProgramArguments:0 string $probe/Confluxor.Workflows.Tests"; pb "Add :ProgramArguments:1 string service"
  pb "Delete :StandardInPath" 2>/dev/null
  pb "Set :StandardOutPath $RUNNER_TEMP/$1.log"; pb "Set :StandardErrorPath $RUNNER_TEMP/$1.log"
  [ "$2" = with ] && pb "Add :EnvironmentVariables:CONFLUXOR_CHATGPT_OAUTH_CRL_DOWNLOAD string enabled"
  launchctl bootstrap "$domain" "$copy"; echo "bootstrap exit $?"
  for _ in $(seq 60); do grep -q RESULT "$RUNNER_TEMP/$1.log" 2>/dev/null && break; sleep 1; done
  cat "$RUNNER_TEMP/$1.log"; launchctl bootout "$domain/trial.$1" 2>/dev/null
}
echo "== same launchd environment as the installed service"; run_as_service asinstalled without
echo "== control: the same, plus the setting written into the plist"; run_as_service withsetting with
dotnet "$rel/host/ConfluxorHost.dll" local stop; echo "stop exit $?"
