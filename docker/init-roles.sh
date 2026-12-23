#!/bin/sh
# Runs once, when the PostgreSQL volume is empty. Makes the owner and the app login.
set -eu
psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d postgres \
  -v owner_pw="$KJS_OWNER_PASSWORD" -v app_pw="$KJS_APP_PASSWORD" <<'SQL'
CREATE ROLE kjs_owner LOGIN PASSWORD :'owner_pw';
CREATE ROLE kjs_app LOGIN PASSWORD :'app_pw';
CREATE DATABASE kjs_people OWNER kjs_owner;
REVOKE ALL ON DATABASE kjs_people FROM PUBLIC;
GRANT CONNECT ON DATABASE kjs_people TO kjs_app;
SQL
