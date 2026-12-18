#!/bin/bash
# Quick SQL helper: tools/q.sh "SELECT ..."   (profile + warehouse overridable via env)
exec databricks experimental aitools tools query --profile "${DATABRICKS_CONFIG_PROFILE:?set DATABRICKS_CONFIG_PROFILE}" --warehouse "${WAREHOUSE_ID:-<warehouse-id>}" -o csv "$@"
