#!/usr/bin/env bash

# Beehive setup script
# Creates the .env files Beehive needs, for running it with Docker and for development. It is safe to
# run again: files and secrets that exist are kept, only what is missing is added. In files
# that exist, it changes only old host names of the Docker services (plane-* and beehive-minio).
# https://github.com/leoliu5550/beehive

# Set colors for output messages
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
BOLD='\033[1m'
NC='\033[0m' # No Color

# The paths below are relative to the repository root
cd "$(dirname "${BASH_SOURCE[0]}")" || exit 1

# Print header
echo -e "${BOLD}${BLUE}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo -e "${BOLD}${BLUE}                  Beehive - Project Management Tool                   ${NC}"
echo -e "${BOLD}${BLUE}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo -e "${BOLD}Setting up your environment...${NC}\n"

ROOT_ENV="./.env"
API_ENV="./apps/api/.env"
LIVE_ENV="./apps/live/.env"

# Files this run created, separated by spaces; only their example values may be replaced freely
created_files=" "

was_created() {
    case "$created_files" in
        *" $1 "*) return 0 ;;
        *) return 1 ;;
    esac
}

# Function to handle file copying with error checking
copy_env_file() {
    local source=$1
    local destination=$2

    if [ -f "$destination" ]; then
        echo -e "${GREEN}✓${NC} Kept $destination, which exists already"
        return 0
    fi

    if [ ! -f "$source" ]; then
        echo -e "${RED}Error: Source file $source does not exist.${NC}"
        return 1
    fi

    # Only for the owner, as the file will hold secrets
    if (umask 077 && cp "$source" "$destination"); then
        created_files="$created_files$destination "
        echo -e "${GREEN}✓${NC} Created $destination"
    else
        echo -e "${RED}✗${NC} Failed to create $destination"
        return 1
    fi
}

# Print the value of a key as it is written in an env file, quotes included
get_raw_value() {
    sed -n "s/^$1=//p" "$2" 2>/dev/null | tail -n 1
}

# Print the value of a key without the quotes around it
get_value() {
    get_raw_value "$1" "$2" | sed -e 's/[[:space:]]*$//' -e 's/^"\(.*\)"$/\1/' -e "s/^'\(.*\)'\$/\1/"
}

# Set a key in an env file, or add it at the end. The value is written as given.
set_raw_value() {
    local key=$1 value=$2 file=$3 content
    content=$(KEY="$key" VALUE="$value" awk '
        index($0, ENVIRON["KEY"] "=") == 1 { if (!done) print ENVIRON["KEY"] "=" ENVIRON["VALUE"]; done = 1; next }
        { print }
        END { if (!done) print ENVIRON["KEY"] "=" ENVIRON["VALUE"] }
    ' "$file") && printf '%s\n' "$content" > "$file"
}

# The Docker services were called plane-* before, and the object storage service was called
# beehive-minio. Give the settings that point to them the new names.
# User names, passwords and names of databases stay: the data in the volumes was created with them.
rename_docker_hosts() {
    local file=$1 plane_pattern storage_pattern keys content
    # KEY=, a quote, scheme://user:password@ - each if there is one - then exactly the old host name
    plane_pattern="^((POSTGRES_HOST|REDIS_HOST|RABBITMQ_HOST|DATABASE_URL|REDIS_URL|AMQP_URL)=[\"']?([A-Za-z][A-Za-z0-9+.-]*://([^/?#[:space:]]*@)?)?)plane-(db|redis|mq)([]:/?#\"'[:space:]]|\$)"
    storage_pattern="^((AWS_S3_ENDPOINT_URL)=[\"']?([A-Za-z][A-Za-z0-9+.-]*://([^/?#[:space:]]*@)?)?)(plane|beehive)-minio([]:/?#\"'[:space:]]|\$)"

    keys=$({ sed -nE "s~$plane_pattern.*~\2~p" "$file"; sed -nE "s~$storage_pattern.*~\2~p" "$file"; } | sort -u | tr '\n' ' ')
    if [ -z "$keys" ]; then return 0; fi

    # The dot keeps empty lines at the end of the file
    if content=$(sed -E -e "s~$plane_pattern~\1beehive-\5\6~" -e "s~$storage_pattern~\1beehive-object-storage\6~" "$file" && printf '.') && printf '%s' "${content%.}" > "$file"; then
        echo -e "${GREEN}✓${NC} Updated Docker service host names in $file: ${keys% }"
    else
        echo -e "${RED}✗${NC} Failed to update Docker service host names in $file"
        return 1
    fi
}

# True for an empty value and for the values of the example files, which are public
is_placeholder() {
    case "$1" in
        "" | "access-key" | "secret-key") return 0 ;;
        *) return 1 ;;
    esac
}

random_string() {
    LC_ALL=C tr -dc "$1" < /dev/urandom | head -c "$2"
}

# Export character encoding settings for macOS compatibility
export LC_ALL=C
export LC_CTYPE=C
echo -e "${YELLOW}Setting up environment files...${NC}"

# Copy all environment example files
services=("" "web" "api" "space" "admin" "live")
success=true

for service in "${services[@]}"; do
    if [ "$service" == "" ]; then
        # Handle root .env file
        prefix="./"
    else
        # Handle service .env files in apps folder
        prefix="./apps/$service/"
    fi

    copy_env_file "${prefix}.env.example" "${prefix}.env" || success=false
done

if [ ! -f "$ROOT_ENV" ] || [ ! -f "$API_ENV" ] || [ ! -f "$LIVE_ENV" ]; then
    echo -e "${RED}✗${NC} $ROOT_ENV, $API_ENV or $LIVE_ENV is missing, so no secrets were generated."
    exit 1
fi

# With files of before, there may be containers of an older version, too
updating=true
if was_created "$ROOT_ENV" && was_created "$API_ENV"; then updating=false; fi

# Their permissions are not changed: whoever runs docker compose may not be their owner, but has to read them
open_files=$(find .env apps/*/.env -perm -004 2>/dev/null | tr '\n' ' ')
if [ -n "$open_files" ]; then
    echo -e "${YELLOW}!${NC} Every user of this machine can read ${open_files% }, which may hold secrets. If you also run docker compose with this account: chmod 600 ${open_files% }"
fi

# The public address, which docker-compose.yml reads from the root .env. Older files do not have it.
api_web_url=$(get_value WEB_URL "$API_ENV")
if was_created "$ROOT_ENV" || [ -z "$(get_value WEB_URL "$ROOT_ENV")" ]; then
    # An address set in the API file belongs to a server that was set up before; the example has port 8000
    case "$api_web_url" in
        "" | "http://localhost:8000") web_url="http://localhost" ;;
        *) web_url=${api_web_url%/} ;;
    esac
    set_raw_value WEB_URL "\"$web_url\"" "$ROOT_ENV" || success=false
    echo -e "${YELLOW}!${NC} WEB_URL, the public address, is $web_url. Change it in $ROOT_ENV if that is wrong."
fi

for env_file in "$ROOT_ENV" "$API_ENV" "$LIVE_ENV"; do
    rename_docker_hosts "$env_file" || success=false
done

# Database and queue keep the names and passwords of their first start. If only one of the two files is
# new, it takes them from the other, as the examples may have different ones.
account_source="" account_target=""
if was_created "$ROOT_ENV" && ! was_created "$API_ENV"; then account_source=$API_ENV; account_target=$ROOT_ENV; fi
if was_created "$API_ENV" && ! was_created "$ROOT_ENV"; then account_source=$ROOT_ENV; account_target=$API_ENV; fi
if [ -n "$account_source" ]; then
    copied_keys=""
    for key in POSTGRES_USER POSTGRES_PASSWORD POSTGRES_DB RABBITMQ_USER RABBITMQ_PASSWORD RABBITMQ_VHOST; do
        if [ -z "$(get_value "$key" "$account_source")" ]; then continue; fi
        if set_raw_value "$key" "$(get_raw_value "$key" "$account_source")" "$account_target"; then
            copied_keys="$copied_keys $key"
        else
            success=false
        fi
    done
    if [ -n "$copied_keys" ]; then
        echo -e "${GREEN}✓${NC} Copied from $account_source to $account_target:$copied_keys"
    fi
fi

echo -e "\n${YELLOW}Checking secrets...${NC}"

# SECRET_KEY for Django. Never replaced: it encrypts settings stored in the database.
if [ -n "$(get_value SECRET_KEY "$API_ENV")" ]; then
    echo -e "${GREEN}✓${NC} Kept SECRET_KEY in $API_ENV"
else
    SECRET_KEY=$(random_string 'a-z0-9' 50)
    if [ -n "$SECRET_KEY" ] && set_raw_value SECRET_KEY "\"$SECRET_KEY\"" "$API_ENV"; then
        echo -e "${GREEN}✓${NC} Generated SECRET_KEY in $API_ENV"
    else
        echo -e "${RED}✗${NC} Failed to generate SECRET_KEY. Ensure 'tr' and 'head' are available on your system."
        success=false
    fi
fi

# Object-storage credentials; the root and API env files must share them. Those of a file that
# existed before are in use, so they are only copied to a new file, never replaced.
storage_note=""
if was_created "$ROOT_ENV" && was_created "$API_ENV"; then
    storage_access_key="\"$(random_string 'A-Za-z0-9' 20)\""
    storage_secret_key="\"$(random_string 'A-Za-z0-9' 40)\""
    storage_targets="$ROOT_ENV $API_ENV"
    storage_note="Generated object-storage credentials in $ROOT_ENV and $API_ENV"
elif was_created "$ROOT_ENV" || was_created "$API_ENV"; then
    if was_created "$ROOT_ENV"; then storage_source=$API_ENV; storage_targets=$ROOT_ENV; else storage_source=$ROOT_ENV; storage_targets=$API_ENV; fi
    storage_access_key=$(get_raw_value AWS_ACCESS_KEY_ID "$storage_source")
    storage_secret_key=$(get_raw_value AWS_SECRET_ACCESS_KEY "$storage_source")
    storage_note="Copied the object-storage credentials of $storage_source to $storage_targets"
fi
if [ -n "$storage_note" ]; then
    for env_file in $storage_targets; do
        set_raw_value AWS_ACCESS_KEY_ID "$storage_access_key" "$env_file" &&
            set_raw_value AWS_SECRET_ACCESS_KEY "$storage_secret_key" "$env_file" || success=false
    done
    echo -e "${GREEN}✓${NC} $storage_note"
else
    echo -e "${GREEN}✓${NC} Kept the object-storage credentials"
fi
if is_placeholder "$(get_value AWS_SECRET_ACCESS_KEY "$ROOT_ENV")"; then
    echo -e "${YELLOW}!${NC} AWS_SECRET_ACCESS_KEY in $ROOT_ENV is empty or the public example value. Set your own on a server."
fi
if [ "$(get_value AWS_ACCESS_KEY_ID "$ROOT_ENV")" != "$(get_value AWS_ACCESS_KEY_ID "$API_ENV")" ] ||
    [ "$(get_value AWS_SECRET_ACCESS_KEY "$ROOT_ENV")" != "$(get_value AWS_SECRET_ACCESS_KEY "$API_ENV")" ]; then
    echo -e "${YELLOW}!${NC} The object-storage credentials in $ROOT_ENV and $API_ENV differ; development needs them to be the same."
fi

# The key the API and the live server share. Nothing stored depends on it, so the public example value
# is replaced in files that exist, too.
api_live_key=$(get_value LIVE_SERVER_SECRET_KEY "$API_ENV")
live_live_key=$(get_value LIVE_SERVER_SECRET_KEY "$LIVE_ENV")
if ! is_placeholder "$api_live_key" && ! is_placeholder "$live_live_key"; then
    if [ "$api_live_key" == "$live_live_key" ]; then
        echo -e "${GREEN}✓${NC} Kept LIVE_SERVER_SECRET_KEY"
    else
        echo -e "${RED}✗${NC} LIVE_SERVER_SECRET_KEY differs between $API_ENV and $LIVE_ENV. Give both the same value."
        success=false
    fi
elif ! is_placeholder "$api_live_key"; then
    set_raw_value LIVE_SERVER_SECRET_KEY "$(get_raw_value LIVE_SERVER_SECRET_KEY "$API_ENV")" "$LIVE_ENV" || success=false
    echo -e "${GREEN}✓${NC} Copied LIVE_SERVER_SECRET_KEY of $API_ENV to $LIVE_ENV"
elif ! is_placeholder "$live_live_key"; then
    set_raw_value LIVE_SERVER_SECRET_KEY "$(get_raw_value LIVE_SERVER_SECRET_KEY "$LIVE_ENV")" "$API_ENV" || success=false
    echo -e "${GREEN}✓${NC} Copied LIVE_SERVER_SECRET_KEY of $LIVE_ENV to $API_ENV"
else
    live_key=$(random_string 'A-Za-z0-9' 50)
    if [ -n "$live_key" ] &&
        set_raw_value LIVE_SERVER_SECRET_KEY "\"$live_key\"" "$API_ENV" &&
        set_raw_value LIVE_SERVER_SECRET_KEY "\"$live_key\"" "$LIVE_ENV"; then
        echo -e "${GREEN}✓${NC} Generated LIVE_SERVER_SECRET_KEY in $API_ENV and $LIVE_ENV"
    else
        echo -e "${RED}✗${NC} Failed to generate LIVE_SERVER_SECRET_KEY"
        success=false
    fi
fi

# Node dependencies, which only development needs
echo -e "\n${YELLOW}Installing Node dependencies...${NC}"
node_ready=false
if ! command -v node > /dev/null 2>&1; then
    echo -e "${YELLOW}!${NC} Skipped: Node.js was not found. Running Beehive with Docker does not need it; development does."
else
    # Activate pnpm (version set in package.json); recent Node.js versions come without Corepack
    if command -v corepack > /dev/null 2>&1; then
        corepack enable pnpm || success=false
    fi
    if command -v pnpm > /dev/null 2>&1; then
        if pnpm install; then node_ready=true; else success=false; fi
    else
        echo -e "${YELLOW}!${NC} Skipped: pnpm was not found. Running Beehive with Docker does not need it; development does."
    fi
fi

# COMPOSE_FILE in the root .env decides whether the images are downloaded or built
prebuilt=false
case "$(get_value COMPOSE_FILE "$ROOT_ENV")" in
    *docker-compose.prebuilt.yml*) prebuilt=true ;;
esac

# Summary
echo -e "\n${YELLOW}Setup status:${NC}"
if [ "$success" = true ]; then
    echo -e "${GREEN}✓${NC} Environment setup completed successfully!\n"
    echo -e "${BOLD}To run Beehive with Docker:${NC}"
    echo -e "1. On a server, set WEB_URL in .env to its public address (see docs/install.md)"
    if [ "$prebuilt" = true ]; then
        echo -e "2. Download the prebuilt images: ${BOLD}docker compose pull${NC}"
        echo -e "   Remove the old containers, which keeps the data: ${BOLD}docker compose down --remove-orphans${NC}"
        echo -e "   Start it: ${BOLD}docker compose up -d${NC}"
    elif [ "$updating" = true ]; then
        echo -e "2. Build it: ${BOLD}docker compose build${NC}"
        echo -e "   Remove the old containers, which keeps the data: ${BOLD}docker compose down --remove-orphans${NC}"
        echo -e "   Start it: ${BOLD}docker compose up -d${NC}"
    else
        echo -e "2. Build and start it: ${BOLD}docker compose up --build -d${NC}"
    fi
    if [ "$updating" = true ]; then
        echo -e "   ${YELLOW}Do not leave out the second command after an update:${NC} an old database container that still runs can damage the data (see docs/upgrade.md)"
    fi
    if [ "$prebuilt" != true ]; then
        echo -e "   To download prebuilt images instead of building, set COMPOSE_FILE in .env as shown in .env.example, then run this script again for the commands"
    fi
    echo -e "3. Create the first admin at <your address>/god-mode/, by default http://localhost/god-mode/"
    echo -e "\n${BOLD}To develop Beehive:${NC}"
    if [ "$node_ready" != true ]; then
        echo -e "0. Install Node.js and pnpm (see CONTRIBUTING.md), then run this script again"
    fi
    if [ "$updating" = true ]; then
        echo -e "1. After an update, remove the old containers first: ${BOLD}docker compose -f docker-compose-local.yml down --remove-orphans${NC}"
        echo -e "   Start the API and its services: ${BOLD}docker compose -f docker-compose-local.yml up -d${NC}"
    else
        echo -e "1. Start the API and its services: ${BOLD}docker compose -f docker-compose-local.yml up -d${NC}"
    fi
    echo -e "2. Start the web apps: ${BOLD}pnpm dev${NC}"
    echo -e "3. Create the first admin at http://localhost:3001/god-mode/"
else
    echo -e "${RED}✗${NC} Some issues occurred during setup. Please check the errors above.\n"
    echo -e "For help, visit: ${BLUE}https://github.com/leoliu5550/beehive${NC}"
    exit 1
fi
