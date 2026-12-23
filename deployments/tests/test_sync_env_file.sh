#!/usr/bin/env bash
# Regression test: an upgrade carries values over from the old plane.env unchanged,
# including values that contain "=", quotes and characters special to sed.
# Run from the repo root: bash deployments/tests/test_sync_env_file.sh
fail=0
for script in deployments/cli/community/install.sh deployments/swarm/community/swarm.sh; do
    dir=$(mktemp -d)
    cat > "$dir/plane.env.bak" <<'EOF'
WEB_URL=https://plane.example.com/a|b
DATABASE_URL=postgresql://u:p@db:5432/plane?sslmode=require&x=1
LDAP_BIND_DN='CN=Plane Svc,OU=Service Accounts,DC=example,DC=local'
LDAP_BIND_PASSWORD='p$HOME #1 & "q" \n\\ `x` |/%='
LDAP_BASE_DN=DC=example,DC=local
EOF
    # the new template: same keys at their defaults, plus one the old file lacks
    sed 's/=.*/=/' "$dir/plane.env.bak" > "$dir/plane.env"
    echo "NEW_KEY=default" >> "$dir/plane.env"
    { cat "$dir/plane.env.bak"; echo "NEW_KEY=default"; } > "$dir/expected"
    (
        OS_NAME=$(uname)
        PLANE_INSTALL_DIR="$dir"
        DOCKER_ENV_PATH="$dir/plane.env"
        # load only the helper functions, not the installer's top-level code
        eval "$(awk '/^function (getEnvValue|updateEnvFile|syncEnvFile)\(/{p=1} p{print} /^}/{p=0}' "$script")"
        updateCustomVariables() { :; }
        syncEnvFile 2>/dev/null
    )
    if ! diff "$dir/expected" "$dir/plane.env"; then
        echo "FAIL $script: values changed during the upgrade"
        fail=1
    fi
    rm -rf "$dir"
done
[ $fail -eq 0 ] && echo OK
exit $fail
