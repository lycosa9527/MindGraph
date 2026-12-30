#!/usr/bin/env bash
# Run the same checks as .github/workflows/ci.yml (backend + frontend).
# Usage (WSL): ./scripts/ci-local.sh
# Optional:   ./scripts/ci-local.sh --backend-only | --frontend-only
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

RUN_BACKEND=1
RUN_FRONTEND=1

while [[ $# -gt 0 ]]; do
  case "$1" in
    --backend-only)
      RUN_FRONTEND=0
      shift
      ;;
    --frontend-only)
      RUN_BACKEND=0
      shift
      ;;
    -h | --help)
      echo "Usage: $0 [--backend-only | --frontend-only]"
      echo "Mirrors .github/workflows/ci.yml locally (conda python313, frontend, chrome-extension, word-addin)."
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      exit 2
      ;;
  esac
done

log() {
  echo "[ci-local] $*"
}

activate_python313() {
  if [[ -n "${CONDA_DEFAULT_ENV:-}" ]] && [[ "${CONDA_DEFAULT_ENV}" == "python313" || "${CONDA_DEFAULT_ENV}" == "mindgraph" ]]; then
    return 0
  fi
  for conda_sh in \
    "${HOME}/miniconda3/etc/profile.d/conda.sh" \
    "${HOME}/anaconda3/etc/profile.d/conda.sh" \
    "/opt/conda/etc/profile.d/conda.sh"; do
    if [[ -f "${conda_sh}" ]]; then
      # shellcheck source=/dev/null
      source "${conda_sh}"
      for env_name in python313 mindgraph; do
        if conda activate "${env_name}" 2>/dev/null; then
          return 0
        fi
      done
    fi
  done
  echo "[ci-local] ERROR: conda env python313 or mindgraph not found. Activate manually and re-run." >&2
  exit 1
}

activate_frontend_node() {
  if [[ -f "${HOME}/.nvm/nvm.sh" ]]; then
    # shellcheck source=/dev/null
    source "${HOME}/.nvm/nvm.sh"
    (
      cd "${REPO_ROOT}/frontend"
      nvm use
    )
    return 0
  fi
  local nvmrc_version
  nvmrc_version="$(tr -d '[:space:]' < "${REPO_ROOT}/frontend/.nvmrc")"
  local node_bin="${HOME}/.nvm/versions/node/v${nvmrc_version}/bin"
  if [[ -x "${node_bin}/npm" ]]; then
    export PATH="${node_bin}:${PATH}"
    return 0
  fi
  if command -v npm >/dev/null 2>&1; then
    log "WARN: using npm on PATH (nvm not found); prefer Node from frontend/.nvmrc"
    return 0
  fi
  echo "[ci-local] ERROR: npm not found. Install Node $(cat "${REPO_ROOT}/frontend/.nvmrc") via nvm." >&2
  exit 1
}

warn_missing_libzbar() {
  if command -v dpkg-query >/dev/null 2>&1; then
    if ! dpkg-query -W -f='${Status}' libzbar0 2>/dev/null | grep -q "install ok installed"; then
      log "WARN: libzbar0 not installed (CI installs it). Run: sudo apt-get install -y libzbar0"
    fi
    return 0
  fi
  if ! ldconfig -p 2>/dev/null | grep -q libzbar; then
    log "WARN: libzbar may be missing (CI: sudo apt-get install -y libzbar0)"
  fi
}

run_backend() {
  log "=== backend (matches ci.yml backend job) ==="
  cd "${REPO_ROOT}"
  activate_python313
  warn_missing_libzbar
  if [[ -z "${DATABASE_URL:-}" ]]; then
    export DATABASE_URL="postgresql://mindgraph_user:mindgraph_password@localhost:5432/mindgraph"
  fi

  log "Ruff (lint + format)"
  ruff check .
  ruff format --check .

  log "No inline lint suppressions"
  python scripts/lint/lint_no_inline_disables.py

  log "RLS session and dependency-order guards"
  python scripts/lint/lint_rls_session.py
  python scripts/lint/lint_rls_dep_order.py
  python scripts/lint/lint_admin_panel_access.py

  log "Redis async connection options guard"
  python scripts/lint/lint_redis_connection_options.py

  log "Pylint four-rule audit (AST baseline)"
  python scripts/lint/audit_pylint_four_rules.py --fail

  log "basedpyright (strict; see pyproject.toml)"
  python -m basedpyright .

  log "App import smoke"
  python -c "from main import app; assert app.title"

  log "Privacy policy (static HTML for Chrome Web Store crawlers)"
  PYTHONPATH=. python scripts/render_privacy_policy_html.py
  PYTHONPATH=. python scripts/check_privacy_policy_crawlable.py

  log "Pylint (full Python tree; minimal policy disables)"
  python -m pylint services routers agents clients config utils scripts tests tasks \
    models uvicorn_config.py alembic/env.py \
    --fail-under=10.0

  log "Pytest (focused + collab)"
  pytest -q \
    tests/test_redis_connection_options.py \
    tests/test_db_pool_budget.py tests/scripts/test_migration_urls.py \
    tests/test_rls_catalog_reapply.py tests/test_cache_session_closes_before_redis.py \
    tests/test_entity_cache_consistency.py tests/test_user_cache_hash_refresh.py \
    tests/test_redis_retry.py tests/test_redis_circuit_breaker.py \
    tests/test_infra_outage_log.py \
    tests/test_redis_async_loop_reuse.py tests/test_redis_startup_config.py \
    tests/test_diagram_cache_durability.py tests/test_diagram_cache_postgres.py \
    tests/test_redis_token_buffer_flush.py tests/auth/test_api_key_usage_stats.py \
    tests/db/test_fresh_migrations.py tests/db/test_transaction_boundaries.py \
    tests/db/test_feature_transaction_boundaries.py tests/test_mindmate_export_classroom_jobs.py \
    tests/test_knowledge_document_transactions.py tests/test_doc_summary_storage_conflict.py \
    tests/test_vibeflow_publication_content.py tests/test_document_quota.py tests/test_document_filenames.py \
    tests/test_package_readiness.py tests/test_knowledge_settings.py tests/test_endpoint_paths.py tests/db/test_persisted_endpoint_urls.py \
    tests/test_markets_postgres.py \
    tests/test_doc_summary_session.py tests/test_doc_summary_storage.py tests/test_workshop_diagram_put.py \
    tests/test_chat_handoff_lifecycle.py tests/test_chat_handoff_ingest.py \
    tests/test_chat_handoff_api.py tests/test_chat_handoff_revoke.py \
    tests/test_knowledge_publication.py tests/test_file_center_rag_scope.py tests/test_vibeflow_cut.py \
    tests/test_doc_summary_temp.py tests/test_personal_knowledge_log.py tests/test_package_rag_wiki_context.py \
    tests/test_doc_summary_package_generate_session.py tests/test_doc_summary_extracted_access.py \
    tests/test_workshop_persistence_order.py tests/test_workshop_update_idempotency.py \
    tests/test_online_collab_hardening.py tests/test_live_spec_pipeline_commands.py \
    tests/test_online_collab_redis_key_helpers.py tests/test_mindmate_stream_session_release.py \
    tests/test_collab_ws_json_limits.py \
    tests/test_workshop_update_flush_gate.py \
    tests/test_workshop_ws_integration.py \
    tests/test_online_collab_phase8.py \
    tests/test_workshop_collab_backend.py \
    tests/test_online_collab_partial_jsonb.py \
    tests/test_generate_graph_stream_collab.py \
    tests/test_collab_palette_sync.py \
    tests/test_workshop_editor_redis_merge.py \
    tests/test_ws_fanout.py \
    tests/test_mindmate_seminar_library_archive.py \
    tests/test_mindmate_seminar_group_members.py \
    tests/test_mindmate_seminar_backend.py \
    tests/test_mindmate_seminar_cited_files.py \
    tests/test_mindmate_seminar_highlights.py \
    tests/test_mindmate_seminar_brief_edit.py \
    tests/test_mindmate_seminar_background_files.py \
    tests/test_mindmate_seminar_background_preview.py \
    tests/test_seminar_cos_sync.py \
    tests/test_seminar_disk_names.py \
    tests/test_seminar_disk_cache_cleanup.py \
    tests/test_mindmate_seminar_dify_stream.py \
    tests/test_mindmate_seminar_minutes_draft.py \
    tests/test_face_chat_template_prompts.py \
    tests/test_mindmate_seminar_mention.py \
    tests/test_seminar_message.py \
    tests/test_seminar_office_text_preview.py \
    tests/test_reply_docx_title.py \
    tests/test_reply_markdown_docx.py \
    tests/test_legacy_office_convert.py \
    tests/services/test_public_static_middleware.py \
    tests/test_mindmate_seminar_ws_broadcast.py \
    tests/test_mindmate_notify_presence.py \
    tests/test_collab_synthetic_probe.py \
    tests/test_workshop_join_resume_tokens.py \
    tests/test_organization_mindmate_avatar.py \
    tests/test_org_subscription.py \
    tests/test_school_tier.py \
    tests/utils/test_school_public_host.py \
    tests/services/test_tencent_dnspod.py \
    tests/auth/test_oauth_school_handoff.py \
    tests/test_public_temp_image_url.py \
    tests/test_pwa_manifest.py \
    tests/test_image_proxy.py \
    tests/test_diagram_share_links.py \
    tests/test_diagram_share_invite.py \
    tests/test_resend_mail.py \
    tests/test_teaching_design_template_store.py \
    tests/test_teaching_design_template_admin.py \
    tests/test_teaching_design_docx_export_api.py \
    tests/test_teaching_design_flag.py \
    tests/test_library_teaching_design.py \
    tests/test_home_library_handoff.py \
    tests/test_dify_user_key.py \
    tests/test_dify_file_upload_types.py \
    tests/test_org_dify_inputs.py \
    tests/test_worksheet_docx.py \
    tests/test_mindbot_bind_messages.py \
    tests/test_dingtalk_bind_imports.py \
    tests/test_mindbot_pair_code_handler.py \
    tests/test_bind_code_parse.py \
    tests/test_generate_dingtalk_identity.py \
    tests/test_temp_image_storage.py \
    tests/test_serve_temp_image.py \
    tests/test_library_save_user_notices.py \
    tests/test_generation_skip_registry.py \
    tests/test_generation_result_cache.py \
    tests/test_generation_result_coalesce.py \
    tests/test_generation_result_cache_live.py \
    tests/test_org_result_cache.py \
    tests/test_org_custom_llm.py \
    tests/test_mindbot_library_save_reply.py \
    tests/test_assistant_markdown.py \
    tests/test_mindbot_dingtalk_diagram_display.py \
    tests/test_user_daily_token_quota.py \
    tests/auth/test_user_session_prefs.py \
    tests/auth/test_auth_me_presence.py \
    tests/auth/test_school_sso*.py \
    tests/test_module_activity.py \
    tests/test_dify_http_redirect.py tests/test_dify_conversations_http.py \
    tests/test_national_dashboard.py \
    tests/test_china_geo.py \
    tests/test_ip_geolocation_national_map.py \
    tests/test_llm_daily_token_cap.py \
    tests/test_get_client_ip.py \
    tests/test_refresh_token_reuse.py \
    tests/test_device_limit_kickoff.py \
    tests/test_device_hash_refresh.py \
    tests/test_session_live_redis.py \
    tests/test_security_production_hardening.py \
    tests/test_csrf_protection.py \
    tests/routers/test_health_status.py tests/routers/test_config_features_anonymous.py \
    tests/test_feature_flag_hot_reload.py \
    tests/test_mindagent_runtime.py tests/test_mindagent_library.py tests/test_mindagent_diagrams.py \
    tests/test_oauth_csp.py tests/test_embed_session_handoff.py tests/test_mcp_auth_middleware.py \
    tests/test_workbuddy_canvas_owner.py tests/test_workbuddy_cross_worker_owner.py \
    tests/test_workbuddy_course_resource.py \
    tests/test_teacher_handout_wrap.py tests/test_openclaw_skill_spec_only.py \
    tests/test_workbuddy_skill_bundle.py tests/test_workbuddy_platform_smoke.py \
    tests/test_org_storage_estimate.py \
    tests/services/test_client_abort_asgi.py \
    tests/test_kitty_lane_send.py \
    tests/test_slides_remote_wake.py \
    tests/test_training_remote_wake.py \
    tests/test_training_center*.py tests/test_certification*.py \
    tests/test_startup_banner.py \
    tests/test_privacy_policy_static.py \
    tests/test_privacy_policy_http.py \
    tests/test_workshop_chat_file_service.py \
    tests/test_workshop_diagram_embed.py \
    tests/test_chromium_version.py \
    tests/test_workshop_announce_seed.py \
    tests/test_workshop_archive_channel_children.py \
    tests/test_workshop_tenant_isolation.py \
    tests/db/test_rls_workshop_chat.py \
    tests/test_dingtalk_bind_service.py \
    tests/test_showcase_helpers.py \
    tests/test_celery_manager_stale.py \
    tests/services/test_celery_health_check.py \
    tests/test_startup_deprecations.py \
    tests/test_showcase_create_response.py \
    tests/test_showcase_storage_cos.py \
    tests/test_showcase_withdraw_reason.py \
    tests/test_showcase_e2e_smoke.py \
    tests/test_showcase_cos_live_matrix.py \
    tests/test_showcase_lifecycle_gates.py \
    tests/test_pg_merge_showcase_remap.py \
    tests/test_pg_merge_log_coverage.py \
    tests/test_pg_merge_usage_activities.py \
    tests/test_diagram_folders_api.py \
    tests/test_diagram_duplicate.py \
    tests/test_diagram_folder_style.py \
    tests/test_diagram_learning_sheet_flag.py \
    tests/test_library_learning_sheet.py \
    tests/test_library_course_resource.py \
    tests/test_library_course_resource_serve.py \
    tests/test_library_course_share_access.py \
    tests/test_library_course_resource_routes.py \
    tests/test_workspace_publication_storage.py \
    tests/test_ai_brainstorm_llm_models.py tests/test_canvas_express_llm.py \
    tests/test_llm_request_executor.py tests/test_chat_raw_tool_wire.py \
    tests/test_interactive_pages.py \
    tests/test_interactive_page_mindmate.py \
    tests/test_teaching_workspace.py \
    tests/test_teaching_skill_catalog.py \
    tests/test_teaching_connector_catalog.py \
    tests/test_interactive_page_sandbox.py \
    tests/test_teaching_skill_runtime.py \
    tests/test_local_conversation_fallback.py \
    tests/test_mindmate_folder_style.py \
    tests/test_diagram_spec_size.py \
    tests/test_mind_classroom_tone_prompts.py \
    tests/test_mind_classroom_audience_prompts.py \
    tests/test_mind_classroom_mastery_prompts.py \
    tests/test_mind_classroom_temp_cleanup.py \
    tests/test_mind_classroom_transcript.py \
    tests/test_mind_classroom_steps.py \
    tests/test_mind_classroom_slide_adapter.py \
    tests/test_mind_classroom_rls.py \
    tests/test_learning_space.py \
    tests/test_learning_space_images.py \
    tests/test_learning_space_rls.py \
    tests/auth/test_admin_scope.py \
    tests/auth/test_expert_invite_scope.py \
    tests/auth/test_expert_school_binding.py \
    tests/auth/test_admin_capabilities_frontend_sync.py \
    tests/test_org_city.py \
    tests/test_org_institution_type.py \
    tests/test_library_conversation_clip.py \
    tests/test_diagram_library_saved_flag.py \
    tests/test_auth_login_hero.py \
    tests/test_auth_login_video.py \
    tests/test_cos_env_prefix.py \
    tests/test_rls_policy_column_refs.py \
    tests/test_mind_classroom_celery_log.py \
    tests/test_mind_classroom_enqueue.py \
    tests/test_mind_classroom_job_match.py \
    tests/test_mind_classroom_job_events.py \
    tests/test_kitty_narrate.py \
    tests/test_kitty_idle.py \
    tests/test_generate_text_to_image.py \
    tests/test_zhihui_outline_and_shell.py \
    tests/test_zhihui_lease.py \
    tests/test_mindmap_identity.py \
    tests/test_thinking_map_identity.py \
    tests/test_mindmap_identity_kitty_e2e.py \
    tests/test_diagram_edit.py \
    tests/test_diagram_agent_context.py \
    tests/test_kitty_ack_library.py \
    tests/test_kitty_agent_loop.py \
    tests/test_kitty_speak_then_apply.py \
    tests/test_kitty_compound.py \
    tests/test_kitty_paragraph_loop.py \
    tests/test_kitty_agent_loop_messages.py \
    tests/test_kitty_agent_loop_five_maps.py \
    tests/test_kitty_agent_loop_sams_club.py \
    tests/test_prompt_to_diagram_result.py \
    tests/test_prompt_to_diagram_run.py \
    tests/test_novak_concept_map_compile.py \
    tests/test_legacy_concept_map_convert.py \
    tests/test_tsec_captcha.py \
    tests/test_tsec_aid_encrypted.py \
    tests/test_tsec_result.py \
    tests/test_voice_notes_asr.py \
    tests/test_tencent_asr_v2.py \
    tests/test_tencent_asr_v2_errors.py \
    tests/test_token_refresh_rate_limit.py \
    tests/test_log_user_context.py \
    tests/test_document_filenames.py \
    tests/test_doc_summary_ingest.py \
    tests/test_knowledge_packages_api.py \
    tests/test_training_permissions.py \
    tests/test_training_session_store.py \
    tests/test_training_activity_sse.py \
    tests/test_training_routes.py \
    tests/test_training_storage_keys.py \
    tests/test_training_course_routes.py \
    tests/test_training_course_serialize.py \
    tests/test_training_vod_steps.py \
    tests/test_vod_folders.py \
    tests/test_vod_catalog_routes.py \
    tests/test_vod_permissions.py \
    tests/test_tencent_vod_play_sign.py \
    tests/scripts/test_sync_classroom_video.py \
    tests/test_training_play_advance.py \
    tests/test_training_role_assets.py \
    tests/test_training_audit_log.py \
    tests/test_kitty_mobile_active.py \
    tests/scripts/test_training_roles_kit.py \
    tests/scripts/test_white_cat_emoji.py \
    tests/scripts/test_siamese_cat_emoji.py \
    tests/scripts/test_cat_office_battles.py \
    tests/scripts/test_cat_emoji_stills.py \
    tests/scripts/test_zhilian_junan_video.py \
    tests/scripts/test_dify_db_merge.py \
    tests/scripts/test_wan_tts.py \
    tests/scripts/test_october_update_promo.py \
    tests/test_autocomplete_json_schema.py \
    tests/test_llm_http_errors.py \
    tests/test_mind_map_node_explain_research.py
}

run_frontend() {
  log "=== frontend (matches ci.yml frontend job) ==="
  activate_frontend_node
  cd "${REPO_ROOT}/frontend"

  log "npm ci"
  npm ci

  log "VueUse PURE annotations (Rolldown build hygiene)"
  npm run check:vueuse-pure

  log "DEP0205 regression (Node module hooks)"
  npm run check:dep0205

  log "CLI script smoke (native Node type stripping)"
  npm run check:scripts

  log "npm audit (high severity)"
  npm audit --audit-level=high

  log "Typecheck (vue-tsc)"
  npm run check:types

  log "Vitest (endpoint contracts)"
  npx vitest run tests/endpointCutover.spec.ts tests/useCanvasSelectionReset.spec.ts tests/useKittyAgentConnection.spec.ts tests/mobileRouterRedirects.spec.ts tests/marketPagePay.spec.ts

  log "Vitest (MindAgent)"
  npx vitest run tests/mindagentChat.spec.ts tests/mindagentLanding.spec.ts src/mindagent/ops/ops.spec.mts

  log "Vitest (VOD browser compatibility and locale compilation)"
  npx vitest run tests/vodSdkUuidCompat.spec.ts tests/workshopI18nLiteralAt.spec.ts

  log "Vitest (MindSchool)"
  npx vitest run tests/trainingCenter*.spec.ts tests/certification*.spec.ts tests/studioReports.spec.ts

  log "Vitest (model selection and teaching task routes)"
  npx vitest run tests/canvasLlmMenu.spec.ts tests/canvasLlmMenuDropdown.spec.ts \
    tests/resolveDiagramLlmModel.spec.ts tests/kittyLlmModelSync.spec.ts \
    tests/llmExportWatermark.spec.ts tests/teachingWorkspaceRoutes.spec.ts

  log "Vitest (diagram layout and live canvas editing)"
  npx vitest run tests/mindMapBranchAsDiagramSpec.spec.ts tests/mindMapLayoutOverrides.spec.ts \
    tests/thinkingMapLayoutKnobs.spec.ts tests/thinkingMapLayoutOverrides.spec.ts \
    tests/useKittyDesktopCanvasWakeStream.spec.ts tests/workbuddyAllMaps.spec.ts \
    tests/commitVerifiedLocalDiagramMutation.spec.ts tests/diagramEditApply.spec.ts tests/diagramSessionIsolation.spec.ts

  log "Vitest (workshop reconnect + diagram meta + classroom)"
  npx vitest run tests/useWorkshopReconnect.spec.ts tests/mindmateDiagramMeta.spec.ts \
    tests/useMindClassroomLecture.spec.ts tests/useMindClassroomLectureQueue.spec.ts \
    tests/mindClassroomLaunchState.spec.ts tests/mindClassroomRemoteSteps.spec.ts \
    tests/mindClassroomScript.spec.ts tests/mindClassroomPrepSlot.spec.ts \
    tests/mindClassroomJobApi.spec.ts tests/warmupLectureTts.spec.ts \
    tests/classroomDiagramJob.spec.ts tests/zhihuiDiagramProgress.spec.ts \
    tests/unloadCanvasForLibrarySwitch.spec.ts \
    tests/hierarchicalClipboard.spec.ts tests/hierarchicalClipboardCodec.spec.ts \
    tests/canvasClipboardPaste.spec.ts \
    tests/llmResultsPersist.spec.ts tests/llmResultsPersistAudit.spec.ts \
    tests/llmResultsTeardown.spec.ts tests/diagramImportLlmSlots.spec.ts \
    tests/importedDiagramSpec.spec.ts \
    tests/handdrawnImportManual.spec.ts tests/mindMapFileImport.spec.ts \
    tests/shouldFlushBeforeLibrarySwitch.spec.ts \
    tests/canvasPersistTarget.spec.ts \
    tests/restoreCanvasQueryAfterFailedLibrarySwitch.spec.ts \
    tests/startNewCanvasDiagram.spec.ts \
    tests/canvasBackNavigation.spec.ts \
    tests/canvasShellLayout.spec.ts \
    tests/canvasSidebarNav.spec.ts \
    tests/useCanvasSidebar.spec.ts \
    tests/useClassroomRemotePosition.spec.ts \
    tests/mindMapCollapseOverlayTarget.spec.ts \
    tests/mindMapIdentityMigrate.spec.ts \
    tests/thinkingMapsIdentity.spec.ts \
    tests/doubleBubbleMapDelete.spec.ts \
    tests/doubleBubbleTopicHandles.spec.ts \
    tests/multiFlowTopicHandles.spec.ts \
    tests/useDiagramCanvasVueFlowUi.spec.ts \
    tests/mindMapFitChromeInsets.spec.ts \
    tests/headlessExportSession.spec.ts \
    tests/thinkingMapsAutocompleteLayout.spec.ts \
    tests/mindMapTextWrap.spec.ts \
    tests/bubbleMapAttributeWrap.spec.ts \
    tests/doubleBubbleMapLayout.spec.ts \
    tests/flowMapIdentity.spec.ts \
    tests/flowMapSubsteps.spec.ts \
    tests/flowMapSerpentine.spec.ts \
    tests/flowMapOverlap.spec.ts \
    tests/bridgeMapSerpentine.spec.ts \
    tests/bridgeMapOverlap.spec.ts \
    tests/bridgeMapDimensionClearance.spec.ts \
    tests/bilingualDefaultTemplate.spec.ts \
    tests/bilingualInsertLabel.spec.ts \
    tests/bilingualNodePaint.spec.ts \
    tests/diagramBilingualMeasure.spec.ts \
    tests/multiFlowMapLayout.spec.ts \
    tests/resolveBilingual.spec.ts \
    tests/orgGenerationCache.spec.ts \
    tests/branchMoveHitTest.spec.ts tests/branchMoveDropHit.spec.ts \
    tests/mindMapDropPreviewShapes.spec.ts \
    tests/mindMapSeparation.spec.ts tests/mindMapLoadPreserveSides.spec.ts \
    tests/mindMapNodeUid.spec.ts tests/mindMapSubgraphMerge.spec.ts \
    tests/mindMapStringChildrenAudit.spec.ts \
    tests/tsecCaptcha.spec.ts tests/positionTsecCaptcha.spec.ts \
    tests/markdownKatexSanitize.spec.ts tests/mindmateDiagramPreviewCache.spec.ts \
    tests/mindmateDiagramBrief.spec.ts tests/mindmateExtensionPageContext.spec.ts \
    tests/canvasWorksheetText.spec.ts tests/worksheetDiagramCrop.spec.ts \
    tests/loginRestoresUiLanguage.spec.ts tests/authLoginHero.spec.ts \
    tests/schoolSsoPortal.spec.ts \
    tests/diagramShareLink.spec.ts \
    tests/normalizeAuthUser.spec.ts \
    tests/treeMapAddHandles.spec.ts tests/treeMapSlides.spec.ts tests/treeMapMoveInsert.spec.ts \
    tests/treeMapStructure.spec.ts tests/braceMapAddHandles.spec.ts tests/braceMapSlides.spec.ts \
    tests/braceMapInsert.spec.ts tests/dragPractice.spec.ts tests/dragPracticeMatch.spec.ts \
    tests/diagramSnapshotVersions.spec.ts tests/diagramInsertActions.spec.ts \
    tests/diagramRibbonCapabilities.spec.ts tests/thinkingMapNodeShape.spec.ts \
    tests/legacyConceptMapNovak.spec.ts tests/conceptMapVoiceNovak.spec.ts tests/autoCompleteValidation.spec.ts \
    tests/floatingToolbarNodeDisplay.spec.ts tests/floatingToolbarTemplateAudit.spec.ts \
    tests/mindMapRibbonChrome.spec.ts tests/useMindMapRibbonState.spec.ts \
    tests/toolbarLabelAbbreviation.spec.ts tests/toolbarLabelCollapse.spec.ts \
    tests/authBootstrapDedupe.spec.ts     tests/formatGalleryLanguageMenuLabel.spec.ts \
    tests/voiceNotesMarkdown.spec.ts tests/voiceNotesTranscript.spec.ts tests/voiceNotesAudioWav.spec.ts \
    tests/voiceNotesSaveStatus.spec.ts tests/mobileVoiceNotesFinish.spec.ts \
    tests/mobileCanvasFloatControls.spec.ts \
    tests/authRedirect.spec.ts \
    tests/hasPersistedAuthUser.spec.ts \
    tests/applyTrainingSnapshot.spec.ts tests/trainingStore.spec.ts \
    tests/trainingClient.spec.ts tests/useTrainingFollow.spec.ts \
    tests/useTrainingHeartbeat.spec.ts tests/trainingPadAnchor.spec.ts \
    tests/trainingCourses.spec.ts tests/trainingCourseTitle.spec.ts \
    tests/trainingOverlayDrag.spec.ts \
    tests/presentationSpotlight.spec.ts tests/applyTrainingUiTarget.spec.ts \
    tests/trainingUiLock.spec.ts tests/trainingDeckNav.spec.ts tests/deliverExportFile.spec.ts \
    tests/trainingStageThumb.spec.ts tests/trainingBuilderStore.spec.ts \
    tests/trainingRoles.spec.ts tests/trainingTextBubbles.spec.ts \
    tests/trainingPlayControls.spec.ts tests/requiredTrainingGate.spec.ts tests/trainingFriendLine.spec.ts \
    tests/trainingRemoteView.spec.ts tests/mobileRouterRedirects.spec.ts \
    tests/mindmateHomeModeSwitch.spec.ts tests/recentHistory.spec.ts tests/sidebarNavIconMotion.spec.ts \
    tests/myResourceLibrary.spec.ts tests/libraryMembership.spec.ts tests/saveMindmateClipToLibrary.spec.ts tests/saveMindmateReplyToLibrary.spec.ts tests/mindmateSharePairs.spec.ts tests/mindmateHiddenMessages.spec.ts tests/myLibraryListTime.spec.ts tests/myLibraryViewState.spec.ts tests/libraryWorkReturn.spec.ts tests/mindmateTeachingDesignFlag.spec.ts tests/mindmateHomeLibraryHandoff.spec.ts tests/mindmateSeminarSharePlainText.spec.ts tests/mindmateSeminarDisplay.spec.ts tests/teachingDesignDocxMarkdown.spec.ts tests/floatingAccountMenu.spec.ts tests/workshopMarkdownFences.spec.ts tests/mindMateStoreConversationRoute.spec.ts tests/orgPrivatization.spec.ts tests/persistWorksheetLibrarySave.spec.ts tests/adminCapabilities.spec.ts tests/libraryCourseResources.spec.ts tests/courseResourceFolderPack.spec.ts tests/libraryFolderStyle.spec.ts tests/librarySeminarPresentation.spec.ts \
    tests/libraryFileImport.spec.ts tests/exportSavedDiagram.spec.ts tests/libraryLearningSheetPreview.spec.ts \
    tests/libraryDiagramCopy.spec.ts tests/savedDiagramsDuplicate.spec.ts tests/displayedNodeFontSize.spec.ts \
    tests/teacherBootPage.spec.ts \
    tests/interactivePage.spec.ts tests/interactivePageLifecycle.spec.ts \
    tests/interactivePageSkillImport.spec.ts tests/interactivePageStream.spec.ts \
    tests/interactivePageStudio.spec.ts tests/teachingSkillPicker.spec.ts tests/workspaceConnectors.spec.ts \
    tests/teachingWorkspaceNavigation.spec.ts tests/settingsWorkbuddyPlugin.spec.ts \
    tests/workbuddyCanvasCommands.spec.ts tests/workbuddyCanvasAck.spec.ts tests/workbuddyDiagramSpecific.spec.ts \
    tests/mindMateActiveThread.spec.ts \
    tests/mindmateSeminarLibrarySave.spec.ts \
    tests/mindmateSeminarHome.spec.ts tests/mindmateSeminarArtifacts.spec.ts tests/mindmateSeminarDocPane.spec.ts tests/mindmateSeminarGroup.spec.ts tests/mindmateSeminarHighlights.spec.ts tests/seminarQuestionSwap.spec.ts tests/seminarFilePreview.spec.ts tests/seminarDemo.spec.ts tests/seminarFaceChatDocument.spec.ts tests/seminarFaceChatLive.spec.ts tests/seminarFaceChatReview.spec.ts tests/seminarFaceChatMinutesView.spec.ts tests/seminarFaceChatMindmap.spec.ts tests/seminarFaceChatStudioCache.spec.ts tests/faceChatMicPermission.spec.ts tests/faceChatRecorderView.spec.ts tests/faceChatSpeakerMap.spec.ts tests/faceChatTurnClock.spec.ts \
    tests/mindmateSeminarRoleSelect.spec.ts \
    tests/seminarCustomRoles.spec.ts \
    tests/mindmateContinueSession.spec.ts \
    tests/mindmatePresenceSubscribe.spec.ts \
    tests/workshopTopicChevron.spec.ts \
    tests/workshopChannelTree.spec.ts \
    tests/workshopInitializeOnce.spec.ts \
    tests/workshopMessageLocalPatch.spec.ts \
    tests/workshopComposeFormat.spec.ts \
    tests/workshopDiagramEmbed.spec.ts \
    tests/workshopMessageEditKeys.spec.ts \
    tests/enqueueKittyDesktopExplainNode.spec.ts \
    tests/kittyDesktopExplainNodeAction.spec.ts \
    tests/kittyPendingCanvasAction.spec.ts \
    tests/uploadTrainingFile.spec.ts \
    tests/useCollabGuestAiGate.spec.ts \
    tests/registerKittyDiagramMutationBusCollab.spec.ts \
    tests/collabRemoteEchoFilter.spec.ts \
    tests/applyCollabEditorPresence.spec.ts \
    tests/adminDatabaseMergeOrphans.spec.ts \
    tests/realDiagramRenderings.spec.ts
}

run_chrome_extension() {
  log "=== chrome-extension (vitest unit tests) ==="
  activate_frontend_node
  cd "${REPO_ROOT}/chrome-extension"

  log "npm ci"
  npm ci

  log "Vitest (doc-extract + mindmate)"
  npm test
}

run_word_addin() {
  log "=== word-addin (manifest checks) ==="
  activate_frontend_node
  cd "${REPO_ROOT}/word-addin"

  log "Manifest checks"
  node scripts/validate-manifest.mjs
}

if [[ "${RUN_BACKEND}" -eq 1 ]]; then
  run_backend
fi

if [[ "${RUN_FRONTEND}" -eq 1 ]]; then
  run_frontend
  run_chrome_extension
  run_word_addin
fi

log "OK — local CI passed (same steps as .github/workflows/ci.yml)"
