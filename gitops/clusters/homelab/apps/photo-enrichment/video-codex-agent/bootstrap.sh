#!/bin/sh
set -eu
umask 077
mkdir -p /state/bin /state/home/.ssh /state/control /state/logs /state/inputs
cp /proxmox/id_ed25519 /state/home/.ssh/id_ed25519
cp /github/id_ed25519 /state/home/.ssh/github_ed25519
cp /hostkeys/known_hosts /state/home/.ssh/known_hosts
cat /github-hostkeys/known_hosts >> /state/home/.ssh/known_hosts
chmod 600 /state/home/.ssh/*
printf 'Host github.com
  IdentityFile /state/home/.ssh/github_ed25519
Host *
  IdentitiesOnly yes
  StrictHostKeyChecking yes
  UserKnownHostsFile /state/home/.ssh/known_hosts
' > /state/home/.ssh/config
export HOME=/state/home
cat > /state/bin/ssh <<'EOF'
#!/bin/sh
exec /usr/bin/ssh -F /state/home/.ssh/config -i /state/home/.ssh/id_ed25519 "$@"
EOF
chmod 700 /state/bin/ssh
export PATH=/state/bin:$PATH
export GIT_SSH_COMMAND='/state/bin/ssh'
ssh -o BatchMode=yes root@still-fawn.maas 'cat /root/.ssh/known_hosts' >> /state/home/.ssh/known_hosts
if ! echo 'b452ca20f838a8855a88a41050ee4a694033fff4ea3ecdad5633e6e0e8d13f2b  /state/bin/codex' | sha256sum -c - >/dev/null 2>&1; then
  ssh -o BatchMode=yes root@still-fawn.maas 'tar -C /opt/knowledge-index/luna-backfill/bin -cf - codex codex-exec-server codex-code-mode-host' | tar -C /state/bin -xf -
fi
echo 'b452ca20f838a8855a88a41050ee4a694033fff4ea3ecdad5633e6e0e8d13f2b  /state/bin/codex' | sha256sum -c -
ssh -o BatchMode=yes root@still-fawn.maas 'cat /var/lib/household-video/coordinator-v1/codex-agent-input.tar' | tar -C /state/inputs -xf -
for role in implementer orchestrator; do
  mkdir -p /state/$role/.codex
  if [ ! -s /state/$role/.codex/auth.json ]; then
    ssh -o BatchMode=yes root@still-fawn.maas 'cat /var/lib/ki-luna/.codex/auth.json' > /state/$role/.codex/auth.json.tmp
    chmod 600 /state/$role/.codex/auth.json.tmp
    mv /state/$role/.codex/auth.json.tmp /state/$role/.codex/auth.json
  fi
  printf 'model = "gpt-6-luna"
model_reasoning_effort = "low"
forced_login_method = "chatgpt"
cli_auth_credentials_store = "file"
approval_policy = "on-request"
sandbox_mode = "workspace-write"
' > /state/$role/.codex/config.toml
  CODEX_HOME=/state/$role/.codex /state/bin/codex login status
  if [ ! -d /state/$role/home/.git ]; then
    git clone --depth 1 git@github.com:homeiac/home.git /state/$role/home
  fi
  cp -R /state/inputs/scripts/photos /state/$role/home/scripts/
done
