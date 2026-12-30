# 测试能力清单

> 此文件由 `scripts/manage_test_manifest.py render` 自动生成，请勿手工编辑。

| Capability ID | 中文标题 | 状态 | 测试类型 | 业务入口 | 测试文件 |
|---|---|---|---|---|---|
| console.app-backup.create | 创建应用备份 | active | regression | console.views.center_pool.groupapp_backup.GroupAppsBackupView.post | console/tests/groupapp_backup_migration_test.py::GroupAppsBackupViewWorkflowTests.test_post_starts_group_backup |
| console.app-backup.create-group-missing | 备份不存在的应用时返回 404 | active | regression | console.services.backup_service.GroupAppBackupService.get_group_app_metadata | console/tests/backup_service_test.py::GroupAppBackupMetadataTests.test_get_group_app_metadata_keeps_valid_empty_group_metadata<br>console/tests/backup_service_test.py::GroupAppBackupMetadataTests.test_get_group_app_metadata_rejects_missing_group_before_collecting_components |
| console.app-backup.custom-volume-guard | 组件使用自定义存储时阻止备份 | active | regression | console.views.center_pool.groupapp_backup.GroupAppsBackupView.post | console/tests/groupapp_backup_migration_test.py::GroupAppsBackupViewWorkflowTests.test_post_rejects_custom_volume_usage |
| console.app-backup.delete | 删除应用备份 | active | regression | console.views.center_pool.groupapp_backup.GroupAppsBackupView.delete | console/tests/groupapp_backup_migration_test.py::GroupAppsBackupViewWorkflowTests.test_delete_removes_group_backup |
| console.app-backup.delete-id-required | 删除应用备份前必须提供备份 ID | active | regression | console.views.center_pool.groupapp_backup.GroupAppsBackupView.delete | console/tests/groupapp_backup_migration_test.py::GroupAppsBackupViewWorkflowTests.test_delete_requires_backup_id |
| console.app-backup.delete-in-progress | 备份进行中时阻止删除该备份记录 | active | regression | console.services.backup_service.GroupAppBackupService.delete_group_backup_by_backup_id | console/tests/backup_service_test.py::GroupAppBackupServiceDeleteInProgressTests |
| console.app-backup.delete-status-lookup-failure | 删除备份时状态查询失败返回错误 | active | regression | console.views.center_pool.groupapp_backup.GroupAppsBackupView.delete | console/tests/groupapp_backup_migration_test.py::GroupAppsBackupViewWorkflowTests.test_delete_returns_error_when_status_lookup_fails |
| console.app-backup.export | 导出应用备份 | active | regression | console.views.center_pool.groupapp_backup.GroupAppsBackupExportView.get | console/tests/groupapp_backup_migration_test.py::GroupAppsBackupTransferWorkflowTests.test_export_returns_attachment_response |
| console.app-backup.export-failure | 应用备份导出失败时返回错误 | active | regression | console.views.center_pool.groupapp_backup.GroupAppsBackupExportView.get | console/tests/groupapp_backup_migration_test.py::GroupAppsBackupTransferWorkflowTests.test_export_returns_error_when_service_fails |
| console.app-backup.export-group-missing | 导出备份时拦截不存在的应用组 | active | regression | console.views.center_pool.groupapp_backup.GroupAppsBackupExportView.get | console/tests/groupapp_backup_migration_test.py::GroupAppsBackupTransferWorkflowTests.test_export_rejects_missing_group |
| console.app-backup.export-group-required | 导出应用备份前必须提供组 ID | active | regression | console.views.center_pool.groupapp_backup.GroupAppsBackupExportView.get | console/tests/groupapp_backup_migration_test.py::GroupAppsBackupTransferWorkflowTests.test_export_requires_group_id |
| console.app-backup.export-id-required | 导出备份前必须提供备份 ID | active | regression | console.views.center_pool.groupapp_backup.GroupAppsBackupExportView.get | console/tests/groupapp_backup_migration_test.py::GroupAppsBackupTransferWorkflowTests.test_export_requires_backup_id |
| console.app-backup.export-team-missing | 导出备份时拦截不存在的团队 | active | regression | console.views.center_pool.groupapp_backup.GroupAppsBackupExportView.get | console/tests/groupapp_backup_migration_test.py::GroupAppsBackupTransferWorkflowTests.test_export_rejects_missing_team |
| console.app-backup.export-teamname-required | 导出应用备份前必须提供团队名 | active | regression | console.views.center_pool.groupapp_backup.GroupAppsBackupExportView.get | console/tests/groupapp_backup_migration_test.py::GroupAppsBackupTransferWorkflowTests.test_export_requires_team_name |
| console.app-backup.force-bypass-guards | 强制备份时跳过前置校验 | active | regression | console.views.center_pool.groupapp_backup.GroupAppsBackupView.post | console/tests/groupapp_backup_migration_test.py::GroupAppsBackupViewWorkflowTests.test_post_force_bypasses_backup_guards |
| console.app-backup.group-required | 创建应用备份前必须提供组 ID | active | regression | console.views.center_pool.groupapp_backup.GroupAppsBackupView.post | console/tests/groupapp_backup_migration_test.py::GroupAppsBackupViewWorkflowTests.test_post_requires_group_id |
| console.app-backup.import | 导入应用备份 | active | regression | console.views.center_pool.groupapp_backup.GroupAppsBackupImportView.post | console/tests/groupapp_backup_migration_test.py::GroupAppsBackupTransferWorkflowTests.test_import_creates_restore_record |
| console.app-backup.import-failure | 应用备份导入失败时返回错误 | active | regression | console.views.center_pool.groupapp_backup.GroupAppsBackupImportView.post | console/tests/groupapp_backup_migration_test.py::GroupAppsBackupTransferWorkflowTests.test_import_returns_error_when_service_fails |
| console.app-backup.import-file-required | 导入备份前必须上传备份文件 | active | regression | console.views.center_pool.groupapp_backup.GroupAppsBackupImportView.post | console/tests/groupapp_backup_migration_test.py::GroupAppsBackupTransferWorkflowTests.test_import_requires_file |
| console.app-backup.import-file-size-guard | 拦截超大备份导入文件 | active | regression | console.views.center_pool.groupapp_backup.GroupAppsBackupImportView.post | console/tests/groupapp_backup_migration_test.py::GroupAppsBackupTransferWorkflowTests.test_import_rejects_file_larger_than_limit |
| console.app-backup.import-group-required | 导入应用备份前必须提供组 ID | active | regression | console.views.center_pool.groupapp_backup.GroupAppsBackupImportView.post | console/tests/groupapp_backup_migration_test.py::GroupAppsBackupTransferWorkflowTests.test_import_requires_group_id |
| console.app-backup.list-all | 查询团队全部备份列表 | active | regression | console.views.center_pool.groupapp_backup.AllTeamGroupAppsBackupView.get | console/tests/groupapp_backup_listing_test.py::GroupAppsBackupListingTests.test_all_team_group_apps_backup_view_marks_deleted_groups |
| console.app-backup.list-by-app | 查询单个应用备份列表 | active | regression | console.views.center_pool.groupapp_backup.TeamGroupAppsBackupView.get | console/tests/groupapp_backup_listing_test.py::GroupAppsBackupListingTests.test_team_group_apps_backup_view_returns_backup_list |
| console.app-backup.list-by-app-group-required | 查询应用备份列表时必须提供组 ID | active | regression | console.views.center_pool.groupapp_backup.TeamGroupAppsBackupView.get | console/tests/groupapp_backup_listing_test.py::GroupAppsBackupListingTests.test_team_group_apps_backup_view_requires_group_id |
| console.app-backup.list-status | 查询应用备份状态列表 | active | regression | console.views.center_pool.groupapp_backup.GroupAppsBackupStatusView.get | console/tests/groupapp_backup_migration_test.py::GroupAppsBackupStatusViewTests.test_get_returns_backup_status_list_without_internal_server_info |
| console.app-backup.list-status-empty | 备份状态列表不存在时返回成功空结果 | active | regression | console.views.center_pool.groupapp_backup.GroupAppsBackupStatusView.get | console/tests/groupapp_backup_migration_test.py::GroupAppsBackupStatusViewTests.test_get_returns_success_when_status_not_found |
| console.app-backup.list-status-failure | 备份状态列表查询失败时返回错误 | active | regression | console.views.center_pool.groupapp_backup.GroupAppsBackupStatusView.get | console/tests/groupapp_backup_migration_test.py::GroupAppsBackupStatusViewTests.test_get_returns_error_when_status_query_fails |
| console.app-backup.list-status-group-required | 查询备份状态列表时必须提供组 ID | active | regression | console.views.center_pool.groupapp_backup.GroupAppsBackupStatusView.get | console/tests/groupapp_backup_migration_test.py::GroupAppsBackupStatusViewTests.test_get_requires_group_id |
| console.app-backup.mode-required | 创建应用备份前必须选择模式 | active | regression | console.views.center_pool.groupapp_backup.GroupAppsBackupView.post | console/tests/groupapp_backup_migration_test.py::GroupAppsBackupViewWorkflowTests.test_post_requires_backup_mode |
| console.app-backup.note-required | 创建应用备份前必须填写说明 | active | regression | console.views.center_pool.groupapp_backup.GroupAppsBackupView.post | console/tests/groupapp_backup_migration_test.py::GroupAppsBackupViewWorkflowTests.test_post_requires_backup_note |
| console.app-backup.object-storage-unconfigured | 对象存储未配置时标记备份列表状态 | active | regression | console.views.center_pool.groupapp_backup.TeamGroupAppsBackupView.get | console/tests/groupapp_backup_listing_test.py::GroupAppsBackupListingTests.test_team_group_apps_backup_view_marks_object_storage_unconfigured |
| console.app-backup.query-status | 查询应用备份状态 | active | regression | console.views.center_pool.groupapp_backup.GroupAppsBackupView.get | console/tests/groupapp_backup_migration_test.py::GroupAppsBackupViewWorkflowTests.test_get_returns_group_backup_status |
| console.app-backup.query-status-failure | 查询单个备份状态失败时返回错误 | active | regression | console.views.center_pool.groupapp_backup.GroupAppsBackupView.get | console/tests/groupapp_backup_migration_test.py::GroupAppsBackupViewWorkflowTests.test_get_returns_error_when_status_query_fails |
| console.app-backup.query-status-guard | 查询备份状态时必须提供备份 ID | active | regression | console.views.center_pool.groupapp_backup.GroupAppsBackupView.get | console/tests/groupapp_backup_migration_test.py::GroupAppsBackupViewWorkflowTests.test_get_requires_backup_id |
| console.app-backup.region-app-scope | 按当前 region 应用范围限制备份组件 | active | regression | console.services.backup_service.GroupAppBackupService._get_effective_group_services | console/tests/backup_service_test.py::GroupAppBackupServiceScopeTests |
| console.app-backup.state-service-guard | 有状态组件未关闭时阻止备份 | active | regression | console.views.center_pool.groupapp_backup.GroupAppsBackupView.post | console/tests/groupapp_backup_migration_test.py::GroupAppsBackupViewWorkflowTests.test_post_rejects_running_stateful_services |
| console.app-backup.status-sanitize | 隐藏备份状态中的内部服务端信息 | active | regression | console.views.center_pool.groupapp_backup.GroupAppsBackupStatusView.get | console/tests/groupapp_backup_migration_test.py::GroupAppsBackupStatusViewWorkflowTests.test_get_returns_backup_status_list_without_internal_server_info |
| console.app-backup.version-check | 备份版本与平台版本不一致时阻止恢复 | active | regression | console.services.backup_data_service.PlatformDataBackupServices.version_than | console/tests/backup_data_service_version_than_test.py::VersionThanTests |
| console.app-check.cmd-args-yaml | 将检测出的组件 cmd 和 args 持久化为 YAML 数组 | active | regression | console.services.app_check_service.AppCheckService.save_service_info | console/tests/app_check_k8s_attribute_test.py::AppCheckK8sAttributeTests |
| console.app-config-group.create | 创建应用配置组 | active | regression | console.services.app_config_group.AppConfigGroupService.create_config_group | console/tests/app_config_group_service_test.py::AppConfigGroupServiceWorkflowTests.test_create_config_group_creates_remote_and_local_records |
| console.app-config-group.delete | 删除应用配置组 | active | regression | console.services.app_config_group.AppConfigGroupService.delete_config_group | console/tests/app_config_group_service_test.py::AppConfigGroupServiceWorkflowTests.test_delete_config_group_deletes_remote_and_local_records |
| console.app-config-group.get | 查看应用配置组详情 | active | regression | console.services.app_config_group.AppConfigGroupService.get_config_group | console/tests/app_config_group_service_test.py::AppConfigGroupServiceWorkflowTests.test_get_config_group_returns_built_response |
| console.app-config-group.list | 查询应用配置组列表 | active | regression | console.services.app_config_group.AppConfigGroupService.list_config_groups | console/tests/app_config_group_service_test.py::AppConfigGroupServiceWorkflowTests.test_list_config_groups_returns_items_and_total |
| console.app-config-group.update | 更新应用配置组 | active | regression | console.services.app_config_group.AppConfigGroupService.update_config_group | console/tests/app_config_group_service_test.py::AppConfigGroupServiceWorkflowTests.test_update_config_group_updates_remote_and_local_records |
| console.app-config.volume-service-module-export | 应用配置存储服务模块导出 | active | regression | console.services.app_config.volume_service.volume_service | console/tests/app_config_volume_service_import_test.py::AppConfigVolumeServiceImportTests.test_volume_service_module_exports_package_singleton |
| console.app-create.available-resources | 获取组件配置可用集群资源 | active | regression | console.views.app_create.available_resources.AvailableResourcesView.get | console/tests/available_resources_test.py::AvailableResourcesServiceTests,AvailableResourcesViewTests |
| console.app-creator.full-permissions | App creator full permissions | active | regression | console.services.perm_services.UserKindPermService.get_user_perms | console/tests/perm_services_test.py |
| console.app-export.query-status | 查询应用导出状态 | active | regression | console.services.app_import_and_export_service.AppExportService.get_export_status | console/tests/app_import_and_export_service_test.py::AppExportServiceMetadataTestCase.test_get_export_status_updates_exporting_record_and_wraps_download_url |
| console.app-import.abandon | 放弃应用导入 | active | regression | console.views.center_pool.app_import.CenterAppImportView.delete | console/tests/app_import_and_export_service_test.py::CenterAppImportViewWorkflowTestCase.test_delete_abandons_import |
| console.app-import.create-dir | 创建导入目录 | active | regression | console.views.center_pool.app_import.CenterAppTarballDirView.post | console/tests/app_import_and_export_service_test.py::AppImportPreparationWorkflowTestCase.test_tarball_dir_post_creates_import_dir |
| console.app-import.delete-dir | 删除导入目录 | active | regression | console.views.center_pool.app_import.CenterAppTarballDirView.delete | console/tests/app_import_and_export_service_test.py::AppImportPreparationWorkflowTestCase.test_tarball_dir_delete_removes_import_dir |
| console.app-import.identity-collision | 处理导入应用模板身份冲突 | active | regression | console.services.app_import_and_export_service.AppImportService.__save_enterprise_import_info | console/tests/app_import_and_export_service_test.py::AppImportServiceMetadataTestCase.test_save_enterprise_import_info_splits_same_key_when_name_differs<br>console/tests/app_import_and_export_service_test.py::AppImportServiceMetadataTestCase.test_save_enterprise_import_info_keeps_same_key_and_name_as_multiple_versions<br>console/tests/app_import_and_export_service_test.py::AppImportServiceMetadataTestCase.test_save_enterprise_import_info_splits_same_key_name_version_when_content_differs |
| console.app-import.init | 初始化应用导入 | active | regression | console.views.center_pool.app_import.EnterpriseAppImportInitView.post | console/tests/app_import_and_export_service_test.py::AppImportPreparationWorkflowTestCase.test_enterprise_import_init_creates_record_when_none_exists |
| console.app-import.list-dir | 查询导入目录中的应用包 | active | regression | console.views.center_pool.app_import.CenterAppTarballDirView.get | console/tests/app_import_and_export_service_test.py::AppImportPreparationWorkflowTestCase.test_tarball_dir_get_lists_imported_packages |
| console.app-import.openapi-query-status | 查询 OpenAPI 应用导入状态 | active | regression | console.services.app_import_and_export_service.AppImportService.openapi_deploy_app_get_import_by_event_id | console/tests/app_import_and_export_service_test.py::AppImportStatusUpdateTestCase.test_openapi_deploy_app_get_import_by_event_id_skips_unchanged_status_save |
| console.app-import.query-status | 查询应用导入状态 | active | regression | console.views.center_pool.app_import.CenterAppImportView.get | console/tests/app_import_and_export_service_test.py::CenterAppImportViewWorkflowTestCase.test_get_returns_import_status<br>console/tests/app_import_and_export_service_test.py::CenterAppImportViewWorkflowTestCase.test_get_preserves_database_error_when_transaction_is_broken<br>console/tests/app_import_and_export_service_test.py::AppImportStatusUpdateTestCase.test_get_and_update_import_by_event_id_skips_unchanged_running_status_save<br>console/tests/app_import_and_export_service_test.py::AppImportStatusUpdateTestCase.test_get_and_update_import_by_event_id_saves_partial_success_once |
| console.app-import.start | 开始应用导入 | active | regression | console.views.center_pool.app_import.CenterAppImportView.post | console/tests/app_import_and_export_service_test.py::CenterAppImportViewWorkflowTestCase.test_post_starts_app_import |
| console.app-migrate.port-bind-failure-visible | 端口绑定失败时记录并返回，且不跳过后续端口 | active | regression | console.services.groupapp_recovery.groupapps_migrate.GroupappsMigrateService.__save_port | console/tests/groupapps_migrate_save_port_test.py::SavePortHttpFailureVisibleTest.test_first_port_failure_does_not_skip_second_and_is_reported |
| console.app-migration.cleanup-group-missing | 清理旧应用时拦截已删除的原组 | active | regression | console.views.center_pool.groupapp_migration.GroupAppsView.delete | console/tests/groupapp_backup_migration_test.py::GroupAppsMigrationCleanupTests.test_delete_rejects_missing_original_group |
| console.app-migration.cleanup-group-required | 清理旧应用前必须提供原组 ID | active | regression | console.views.center_pool.groupapp_migration.GroupAppsView.delete | console/tests/groupapp_backup_migration_test.py::GroupAppsMigrationCleanupTests.test_delete_requires_group_id |
| console.app-migration.cleanup-new-group-required | 清理旧应用前必须提供恢复后的组 ID | active | regression | console.views.center_pool.groupapp_migration.GroupAppsView.delete | console/tests/groupapp_backup_migration_test.py::GroupAppsMigrationCleanupTests.test_delete_requires_new_group_id |
| console.app-migration.cleanup-old-app | 恢复后清理旧应用数据 | active | regression | console.views.center_pool.groupapp_migration.GroupAppsView.delete | console/tests/groupapp_backup_migration_test.py::GroupAppsMigrationCleanupTests.test_delete_cleans_old_group_after_restore |
| console.app-migration.cleanup-same-group-noop | 恢复到当前组时跳过清理 | active | regression | console.views.center_pool.groupapp_migration.GroupAppsView.delete | console/tests/groupapp_backup_migration_test.py::GroupAppsMigrationCleanupTests.test_delete_skips_cleanup_when_restored_to_same_group |
| console.app-migration.cleanup-target-group-missing | 清理旧应用时拦截不存在的新组 | active | regression | console.views.center_pool.groupapp_migration.GroupAppsView.delete | console/tests/groupapp_backup_migration_test.py::GroupAppsMigrationCleanupTests.test_delete_rejects_missing_restored_group |
| console.app-migration.query-status | 查询应用迁移状态 | active | regression | console.views.center_pool.groupapp_migration.GroupAppsMigrateView.get | console/tests/groupapp_backup_migration_test.py::GroupAppsMigrationViewWorkflowTests.test_get_returns_migration_status |
| console.app-migration.record-missing | 迁移记录不存在时返回未找到 | active | regression | console.views.center_pool.groupapp_migration.GroupAppsMigrateView.get | console/tests/groupapp_backup_migration_test.py::GroupAppsMigrationViewWorkflowTests.test_get_returns_not_found_when_record_missing |
| console.app-migration.restore-id-required | 查询迁移状态时必须提供恢复 ID | active | regression | console.views.center_pool.groupapp_migration.GroupAppsMigrateView.get | console/tests/groupapp_backup_migration_test.py::GroupAppsMigrationViewWorkflowTests.test_get_requires_restore_id |
| console.app-migration.start | 启动应用迁移 | active | regression | console.views.center_pool.groupapp_migration.GroupAppsMigrateView.post | console/tests/groupapp_backup_migration_test.py::GroupAppsMigrationViewWorkflowTests.test_post_starts_group_migration |
| console.app-migration.target-region-guard | 拦截团队无权限的迁移目标集群 | active | regression | console.views.center_pool.groupapp_migration.GroupAppsMigrateView.post | console/tests/groupapp_backup_migration_test.py::GroupAppsMigrationViewWorkflowTests.test_post_rejects_region_without_team_access |
| console.app-migration.target-team-missing | 拦截不存在的迁移目标团队 | active | regression | console.views.center_pool.groupapp_migration.GroupAppsMigrateView.post | console/tests/groupapp_backup_migration_test.py::GroupAppsMigrationViewWorkflowTests.test_post_rejects_missing_target_team |
| console.app-migration.team-required | 启动应用迁移前必须指定目标团队 | active | regression | console.views.center_pool.groupapp_migration.GroupAppsMigrateView.post | console/tests/groupapp_backup_migration_test.py::GroupAppsMigrationViewWorkflowTests.test_post_requires_target_team |
| console.app-migration.unfinished-record | 查询未完成的应用迁移记录 | active | regression | console.views.center_pool.groupapp_migration.MigrateRecordView.get | console/tests/groupapp_backup_migration_test.py::GroupAppsMigrateRecordViewTests.test_get_returns_unfinished_migration_record |
| console.app-migration.unfinished-record-empty | 无未完成迁移记录时返回已完成状态 | active | regression | console.views.center_pool.groupapp_migration.MigrateRecordView.get | console/tests/groupapp_backup_migration_test.py::GroupAppsMigrateRecordViewTests.test_get_returns_finished_when_no_unfinished_record |
| console.app-migration.unfinished-record-guard | 查询未完成迁移记录时必须提供 group_uuid | active | regression | console.views.center_pool.groupapp_migration.MigrateRecordView.get | console/tests/groupapp_backup_migration_test.py::GroupAppsMigrateRecordViewTests.test_get_requires_group_uuid |
| console.app-migration.usable-region-guard | 目标团队无可用集群时阻止迁移 | active | regression | console.views.center_pool.groupapp_migration.GroupAppsMigrateView.post | console/tests/groupapp_backup_migration_test.py::GroupAppsMigrationViewWorkflowTests.test_post_rejects_when_target_team_has_no_usable_regions |
| console.app-overview.group-visit-batched-access | 按团队区域批量读取应用访问组件和端口 | active | regression | console.views.app_overview.AppGroupVisitView.get | console/tests/app_group_visit_view_test.py::AppGroupVisitBatchAccessTestCase |
| console.app-overview.group-visit-resilience | Keep application access links resilient to stale components | active | regression | GET /console/teams/{team_name}/group/service/visit | console/tests/app_group_visit_view_test.py::AppGroupVisitViewTestCase |
| console.app-publish.candidates | App Publish Candidates | active | regression | console.services.mcp_query_service.call_tool[console.app-publish.candidates] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_app_publish_candidates_returns_models |
| console.app-route.numeric-id | 应用详情路由仅接受数字 ID | active | regression | console.urls[/teams/{tenantName}/groups/{app_id}] | console/tests/group_route_test.py::GroupRouteTests.test_group_detail_route_accepts_numeric_id<br>console/tests/group_route_test.py::GroupRouteTests.test_group_detail_route_rejects_reserved_word_as_id |
| console.app-scale.vertical-gpu-default | 垂直伸缩未传 GPU 时保留组件当前值 | active | regression | console.services.app_actions.app_manage.AppManageService.vertical_upgrade | console/tests/vertical_upgrade_gpu_test.py::VerticalUpgradeGPUTests.test_omitted_gpu_keeps_current_value_instead_of_null<br>console/tests/vertical_upgrade_gpu_test.py::VerticalUpgradeGPUTests.test_omitted_gpu_defaults_to_zero_when_current_is_none<br>console/tests/vertical_upgrade_gpu_test.py::VerticalUpgradeGPUTests.test_explicit_gpu_is_applied_and_sent_to_region |
| console.app-share.complete | App Share Complete | active | regression | console.services.mcp_query_service.call_tool[console.app-share.complete] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_complete_app_share_calls_share_service_complete |
| console.app-share.create-record | App Share Create Record | active | regression | console.services.mcp_query_service.call_tool[console.app-share.create-record] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_app_share_record_supports_snapshot_mode |
| console.app-share.events | App Share Events | active | regression | console.services.mcp_query_service.call_tool[console.app-share.events] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_list_app_share_events_returns_service_and_plugin_events |
| console.app-share.get-event | App Share Get Event | active | regression | console.services.mcp_query_service.call_tool[console.app-share.get-event] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_app_share_event_returns_event_status |
| console.app-share.giveup | App Share Giveup | active | regression | console.services.mcp_query_service.call_tool[console.app-share.giveup] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_giveup_app_share_deletes_draft_record |
| console.app-share.info | App Share Info | active | regression | console.services.mcp_query_service.call_tool[console.app-share.info] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_app_share_info_returns_snapshot_payload |
| console.app-share.start-event | App Share Start Event | active | regression | console.services.mcp_query_service.call_tool[console.app-share.start-event] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_start_app_share_event_calls_sync_event |
| console.app-share.submit-info | App Share Submit Info | active | regression | console.services.mcp_query_service.call_tool[console.app-share.submit-info] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_submit_app_share_info_calls_share_service |
| console.app-status.aggregate-rainbond-components | 根据组件状态聚合 Rainbond 应用状态 | active | regression | console.services.group_service.GroupService.get_app_status | console/tests/group_service_test.py::GroupServiceAppStatusAggregationTests.test_get_app_status_uses_component_aggregation_for_rainbond_apps |
| console.app-status.closed-with-undeploy-components | 将关闭与未部署组件组合识别为应用已关闭 | active | regression | console.services.topological_services.TopologicalService.get_app_status | console/tests/topological_service_test.py::TopologicalServiceAppStatusTests.test_closed_and_undeploy_components_make_app_closed |
| console.app-status.list-closed-with-undeploy-components | 当组件为关闭或未部署时将列表应用状态聚合为关闭 | active | regression | console.services.group_service.GroupService._add_component_status_to_apps | console/tests/group_service_test.py::GroupServiceAppStatusAggregationTests.test_add_component_status_to_apps_marks_closed_when_components_are_closed_or_undeploy |
| console.app-status.missing-region-app-fallback | 区域应用映射缺失时回退组件状态 | active | regression | console.services.group_service.GroupService.get_app_status | console/tests/group_service_test.py::GroupServiceAppStatusAggregationTests.test_get_app_status_uses_component_fallback_when_region_app_mapping_is_missing |
| console.app-status.partial-abnormal-mixed-components | 将运行中与异常混合组件识别为部分异常 | active | regression | console.services.topological_services.TopologicalService.get_app_status | console/tests/topological_service_test.py::TopologicalServiceAppStatusTests.test_mixed_abnormal_components_make_app_partially_abnormal |
| console.app-status.partial-abnormal-some-abnormal | 将 some_abnormal 组件识别为部分异常 | active | regression | console.services.topological_services.TopologicalService.get_app_status | console/tests/topological_service_test.py::TopologicalServiceAppStatusTests.test_some_abnormal_component_makes_app_partially_abnormal |
| console.app-status.region-status-typeddict | 归一化集群应用状态返回（AppStatus TypedDict 落地） | active | regression | console.services.group_service.GroupService.get_app_status | console/tests/group_app_status_typeddict_test.py::GroupAppStatusTypedDictTest |
| console.app-status.vm-import-building-is-starting | VM import building components keep app starting | active | unit | console.services.topological_services.TopologicalService.get_app_status | console/tests/topological_service_test.py::TopologicalServiceAppStatusTests.test_building_components_make_app_starting |
| console.app-status.vm-import-restoring-is-starting | VM import restoring components keep app starting | active | unit | console.services.topological_services.TopologicalService.get_app_status | console/tests/topological_service_test.py::TopologicalServiceAppStatusTests.test_restoring_components_make_app_starting |
| console.app-status.waiting-is-starting | 将 waiting 组件识别为应用启动中 | active | regression | console.services.topological_services.TopologicalService.get_app_status | console/tests/topological_service_test.py::TopologicalServiceAppStatusTests.test_waiting_components_make_app_starting |
| console.app-upgrade.changes | App Upgrade Changes | active | regression | console.services.mcp_query_service.call_tool[console.app-upgrade.changes] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_app_upgrade_changes_returns_diff_payload |
| console.app-upgrade.create-record | App Upgrade Create Record | active | regression | console.services.mcp_query_service.call_tool[console.app-upgrade.create-record] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_app_upgrade_record_calls_upgrade_service |
| console.app-upgrade.deploy-record | App Upgrade Deploy Record | active | regression | console.services.mcp_query_service.call_tool[console.app-upgrade.deploy-record] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_deploy_app_upgrade_record_calls_deploy |
| console.app-upgrade.detail | App Upgrade Detail | active | regression | console.services.mcp_query_service.call_tool[console.app-upgrade.detail] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_app_upgrade_detail_returns_record_and_versions |
| console.app-upgrade.execute-record | App Upgrade Execute Record | active | regression | console.services.mcp_query_service.call_tool[console.app-upgrade.execute-record] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_execute_app_upgrade_record_calls_upgrade_service |
| console.app-upgrade.info | 查询应用升级信息 | active | regression | console.services.mcp_query_service.call_tool[rainbond_get_app_upgrade_info] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_app_upgrade_info_returns_upgrade_items |
| console.app-upgrade.last-record | App Upgrade Last Record | active | regression | console.services.mcp_query_service.call_tool[console.app-upgrade.last-record] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_app_last_upgrade_record_returns_snapshot_metadata |
| console.app-upgrade.local-offline-detail | 离线模式展示本地应用升级详情 | active | regression | console.views.app_upgrade.AppUpgradeInfoView.get | console/tests/app_upgrade_offline_test.py::AppUpgradeOfflineTests::test_offline_upgrade_info_view_calculates_local_details |
| console.app-upgrade.openapi-upgrade-group-id | OpenAPI 升级向记录创建传递 upgrade_group_id | active | regression | console.services.upgrade_services.UpgradeService.openapi_upgrade_app_models | console/tests/upgrade_services_test.py::OpenapiUpgradeGroupIdTests |
| console.app-upgrade.record | App Upgrade Record | active | regression | console.services.mcp_query_service.call_tool[console.app-upgrade.record] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_app_upgrade_record_returns_record_detail |
| console.app-upgrade.record-status-summary | 应用升级记录状态汇总 | active | regression | console.services.upgrade_services.UpgradeService._update_app_record_status | console/tests/upgrade_services_test.py::UpgradeServiceRecordStatusTests |
| console.app-upgrade.records | App Upgrade Records | active | regression | console.services.mcp_query_service.call_tool[console.app-upgrade.records] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_query_app_upgrade_records_returns_paginated_items |
| console.app-upgrade.remote-offline-market-guard | 离线升级流程阻断远程应用市场访问 | active | regression | console.services.upgrade_services.UpgradeService.get_property_changes | console/tests/app_upgrade_offline_test.py::AppUpgradeOfflineTests::test_remote_upgrade_details_skip_market_lookup_when_offline<br>console/tests/market_app_service_test.py::MarketAppServiceOfflineUpgradeTests::test_remote_component_versions_skip_market_lookup_when_offline<br>console/tests/market_app_service_test.py::MarketAppServiceOfflineUpgradeTests::test_remote_model_versions_skip_market_lookup_when_offline<br>console/tests/market_app_service_test.py::MarketAppServiceOfflineUpgradeTests::test_remote_record_versions_skip_market_lookup_when_offline |
| console.app-upgrade.rollback | App Upgrade Rollback | active | regression | console.services.mcp_query_service.call_tool[console.app-upgrade.rollback] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_rollback_app_upgrade_record_calls_restore |
| console.app-upgrade.rollback-records | App Upgrade Rollback Records | active | regression | console.services.mcp_query_service.call_tool[console.app-upgrade.rollback-records] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_app_rollback_records_returns_items |
| console.app-upgrade.runtime-readiness | Upgrade details distinguish operation success from runtime readiness | active | regression | console.services.upgrade_services.UpgradeService.get_app_upgrade_record | console/tests/upgrade_services_test.py::UpgradeRuntimeReadinessTests |
| console.app-version.automatic-snapshot-api | 快照概览不关联模板部署任务 | active | regression | GET /console/teams/{team}/groups/{app}/app-versions/overview | console/tests/app_version_test.py::AutomaticSnapshotOverviewContractTests |
| console.app-version.automatic-snapshot-readiness | 自动快照等待全应用组件完成部署 | active | regression | console.services.app_version_auto_snapshot.AppVersionAutoSnapshotService._ready | console/tests/app_version_auto_snapshot_test.py::AutomaticSnapshotReadinessTests |
| console.app-version.automatic-snapshots | 组件库部署成功后自动生成应用版本快照 | retired | regression | console.services.app_version_auto_snapshot.AppVersionAutoSnapshotService | console/tests/app_version_auto_snapshot_test.py::AutomaticAppSnapshotTests |
| console.app-version.component-diff-details | 生成应用版本组件差异明细 | active | regression | console.services.app_version_service._build_component_diff_details | console/tests/app_version_test.py::AppVersionServiceComponentDiffDetailTestCase.test_build_component_diff_details_tracks_added_removed_and_field_updates<br>console/tests/app_version_test.py::AppVersionServiceComponentDiffDetailTestCase.test_build_component_diff_details_tracks_connect_envs_and_other_changes |
| console.app-version.create-app-from-snapshot | App Version Create App From Snapshot | active | regression | console.services.mcp_query_service.call_tool[console.app-version.create-app-from-snapshot] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_app_from_snapshot_version_installs_hidden_template_into_new_app |
| console.app-version.create-app-from-snapshot-invalid-name | 从快照版本创建应用时拒绝非法目标应用名 | active | regression | console.services.mcp_query_service.call_tool[console.app-version.create-app-from-snapshot-invalid-name] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_app_from_snapshot_version_returns_structured_details_for_illegal_target_app_name |
| console.app-version.create-snapshot | 创建应用版本快照 | active | regression | console.views.app_version.AppVersionSnapshotListView.post | console/tests/app_version_test.py::AppVersionSnapshotListViewPostTestCase<br>console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_app_version_snapshot_calls_app_version_service |
| console.app-version.delete-rollback-record | 删除应用版本回滚记录 | active | regression | console.views.app_version.AppVersionRollbackRecordDetailView.delete | console/tests/app_version_test.py::AppVersionRollbackRecordViewTestCase.test_delete_removes_rollback_record |
| console.app-version.delete-snapshot | 删除应用版本快照 | active | regression | console.views.app_version.AppVersionSnapshotDetailView.delete | console/tests/app_version_test.py::AppVersionSnapshotDetailViewDeleteTestCase |
| console.app-version.delete-snapshot-endpoint | 通过接口删除应用版本快照 | active | regression | console.views.app_version.AppVersionSnapshotDetailView.delete | console/tests/app_version_test.py::AppVersionSnapshotDetailViewDeleteTestCase.test_delete_returns_success_response |
| console.app-version.diff-summary | 汇总应用版本差异 | active | regression | console.services.app_version_service._summarize_diff | console/tests/app_version_test.py::AppVersionServiceDiffSummaryTestCase.test_summarize_diff_keeps_real_component_changes |
| console.app-version.hidden-template-cleanup | 清理应用版本隐藏模板记录 | active | regression | console.services.market_app.market_app_service.delete_rainbond_app_all_info_by_id | console/tests/app_version_test.py::AppVersionTemplateDeleteTestCase.test_delete_rainbond_app_all_info_by_id_cleans_snapshot_relation |
| console.app-version.hidden-template-create | 创建应用版本隐藏模板 | active | regression | console.services.app_version_service.get_or_create_hidden_template | console/tests/app_version_test.py::AppVersionServiceHiddenTemplateTestCase |
| console.app-version.manual-snapshot-acknowledgement | Full manual snapshots clear only stale scoped automatic snapshot warnings | active | regression | console.services.app_version_auto_snapshot.AppVersionAutoSnapshotService.acknowledge_manual_snapshot | console/tests/app_version_auto_snapshot_test.py::ManualSnapshotAcknowledgementTests<br>console/tests/app_version_test.py::AppVersionSnapshotSourceVersionTests |
| console.app-version.market-deploy-snapshot-hook | 模板安装升级与回滚独立于应用快照 | active | regression | console.services.market_app.app_upgrade.AppUpgrade.upgrade | console/tests/app_version_test.py::MarketDeploymentSnapshotHookTests |
| console.app-version.overview | 查看应用版本概览 | active | regression | console.services.app_version_service.get_overview | console/tests/app_version_test.py::AppVersionServiceOverviewTestCase.test_get_overview_promotes_latest_successful_rollback_target_to_current_version<br>console/tests/app_version_test.py::AppVersionServiceOverviewTestCase.test_get_overview_keeps_latest_snapshot_as_current_version_when_newer_than_rollback<br>console/tests/app_version_test.py::AppVersionServiceOverviewTestCase.test_get_overview_promotes_partial_rollback_target_to_current_version<br>console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_app_version_overview_returns_version_center_overview |
| console.app-version.publish-snapshot-proxy-headers | 快照发布时转换网关请求头为市场对象格式 | active | regression | console.services.mcp_query_service.MCPQueryService.publish_snapshot_to_store | console/tests/mcp_query_service_test.py::MCPQueryServiceSnapshotPublishTests |
| console.app-version.restore-builds | 回滚后生成构建任务 | active | regression | console.services.market_app.market_app.MarketApp._generate_builds | console/tests/app_version_test.py::MarketAppBuildGenerationTestCase.test_generate_builds_allows_components_without_source_metadata |
| console.app-version.restore-component-without-source | 无来源信息时恢复组件 | active | regression | console.services.market_app.app_restore.AppRestore._create_component | console/tests/app_version_test.py::AppRestoreSnapshotCompatibilityTestCase.test_create_component_allows_snapshot_without_service_source |
| console.app-version.restore-k8s-attributes | 回滚时恢复组件 K8s 属性 | active | regression | console.services.market_app.new_app.NewApp._save_components | console/tests/app_version_test.py::NewAppSaveComponentsTestCase.test_save_components_overwrites_k8s_attributes_for_new_components |
| console.app-version.restore-legacy-action-type | 兼容旧快照中的操作类型 | active | regression | console.services.app_version_service.AppVersionRollbackRestore._create_component | console/tests/app_version_test.py::AppVersionRollbackRestoreActionTypeTestCase.test_create_component_keeps_snapshot_action_type_for_legacy_snapshot |
| console.app-version.restore-update-service-sources | 回滚时恢复组件来源信息 | active | regression | console.services.market_app.new_app.NewApp._update_components | console/tests/app_version_test.py::NewAppUpdateComponentsTestCase.test_update_components_overwrites_service_sources_when_snapshot_missing_source |
| console.app-version.rollback-create-new-app | 根据快照生成回滚目标应用 | active | regression | console.services.app_version_service.AppVersionRollbackRestore._create_new_app | console/tests/app_version_test.py::AppVersionRollbackRestoreSnapshotCoverageTestCase.test_create_new_app_restores_snapshot_components_missing_from_runtime<br>console/tests/app_version_test.py::AppVersionRollbackRestoreSnapshotCoverageTestCase.test_create_new_app_marks_changed_existing_components_for_update |
| console.app-version.rollback-current-baseline | 快照回滚历史记录当前基线版本 | active | regression | console.services.app_version_service.AppVersionService.rollback_snapshot | console/tests/app_version_test.py::SnapshotRollbackCurrentBaselineTests |
| console.app-version.rollback-plan | 生成回滚组件计划 | active | regression | console.services.app_version_service._build_rollback_component_plan | console/tests/app_version_test.py::AppVersionServiceRollbackPlanTestCase.test_build_rollback_component_plan_marks_changed_and_restored_components |
| console.app-version.rollback-record-detail | 查询应用版本回滚记录详情 | active | regression | console.views.app_version.AppVersionRollbackRecordDetailView.get | console/tests/app_version_test.py::AppVersionRollbackRecordViewTestCase.test_detail_returns_single_rollback_record |
| console.app-version.rollback-record-finished-delete | 删除已完成的回滚记录 | active | regression | console.services.app_version_service.delete_rollback_record | console/tests/app_version_test.py::AppVersionRollbackRecordServiceTestCase.test_delete_rollback_record_removes_finished_record |
| console.app-version.rollback-record-guard | 阻止删除进行中的回滚记录 | active | regression | console.services.app_version_service.delete_rollback_record | console/tests/app_version_test.py::AppVersionRollbackRecordServiceTestCase.test_delete_rollback_record_rejects_unfinished_record |
| console.app-version.rollback-record-list | 查询应用版本回滚记录列表 | active | regression | console.views.app_version.AppVersionRollbackRecordListView.get | console/tests/app_version_test.py::AppVersionRollbackRecordViewTestCase.test_list_returns_rollback_records |
| console.app-version.rollback-record-query | 查询应用版本回滚记录 | active | regression | console.services.app_version_service.list_rollback_records | console/tests/app_version_test.py::AppVersionRollbackRecordServiceTestCase.test_list_rollback_records_filters_app_version_records |
| console.app-version.rollback-record-sync | 查询前同步进行中的回滚记录 | active | regression | console.services.app_version_service.get_rollback_record | console/tests/app_version_test.py::AppVersionRollbackRecordServiceTestCase.test_get_rollback_record_detail_syncs_unfinished_record |
| console.app-version.rollback-record-update-ignore-missing | 回滚记录缺失时忽略状态更新 | active | regression | console.services.market_app.app_restore.AppRestore._update_rollback_record | console/tests/app_version_test.py::AppRestoreRollbackRecordTestCase.test_update_rollback_record_ignores_missing_record |
| console.app-version.rollback-recorded-build-version | 应用快照回滚精确选择记录的组件构建版本 | active | regression | console.services.app_version_service.AppVersionRollbackRestore | console/tests/app_version_test.py::SnapshotRollbackBuildVersionTests |
| console.app-version.rollback-restore-components | 应用版本回滚时恢复缺失组件 | active | regression | console.services.app_version_service.AppVersionRollbackRestore._create_new_app | console/tests/app_version_test.py::AppVersionRollbackRestoreSnapshotCoverageTestCase |
| console.app-version.rollback-snapshot | App Version Rollback Snapshot | active | regression | console.services.mcp_query_service.call_tool[console.app-version.rollback-snapshot] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_rollback_app_version_snapshot_returns_rollback_record |
| console.app-version.rollback-source-versions | 应用快照回滚同步恢复组件库安装版本 | active | regression | console.services.app_version_service.AppVersionRollbackRestore._restore_source_groups | console/tests/app_version_test.py::AppVersionRollbackRestoreSnapshotCoverageTestCase |
| console.app-version.rollback-vm-snapshot-guard | 禁止回滚虚拟机应用版本快照 | active | regression | console.services.app_version_service.AppVersionService.rollback_snapshot | console/tests/app_version_test.py::AppVersionServiceRollbackVMSnapshotGuardTestCase |
| console.app-version.snapshot-delete-guard | 阻止删除最新应用版本快照 | active | regression | console.services.app_version_service.delete_snapshot | console/tests/app_version_test.py::AppVersionServiceDeleteSnapshotTestCase.test_delete_snapshot_rejects_latest_version |
| console.app-version.snapshot-delete-history | 删除历史应用版本快照 | active | regression | console.services.app_version_service.delete_snapshot | console/tests/app_version_test.py::AppVersionServiceDeleteSnapshotTestCase.test_delete_snapshot_removes_historical_version |
| console.app-version.snapshot-detail | 查看应用版本快照详情 | active | regression | console.services.app_version_service.get_snapshot_detail | console/tests/app_version_test.py::AppVersionServiceSnapshotDetailTestCase.test_get_snapshot_detail_includes_previous_version_and_field_diff |
| console.app-version.snapshot-no-change | 无变更时跳过创建快照 | active | regression | console.views.app_version.AppVersionSnapshotListView.post | console/tests/app_version_test.py::AppVersionSnapshotListViewPostTestCase.test_post_returns_no_change_message_when_snapshot_not_created |
| console.app-version.snapshot-pagination | 应用快照历史分页与跨页差异 | active | regression | console.views.app_version.AppVersionSnapshotListView.get | console/tests/app_version_test.py::AppVersionSnapshotPaginationTests |
| console.app-version.snapshot-resource-datetime | Serialize snapshot Kubernetes resource timestamps | active | regression | console.services.app_version_service.AppVersionService.create_snapshot | console/tests/app_snapshot_resource_datetime_test.py::SnapshotResourceDatetimeTests |
| console.app-version.snapshot-share-image-fallback | App Version Snapshot Share Image Fallback | active | regression | console.services.app_version_service | console/tests/app_version_test.py::AppVersionServiceTemplateNormalizationTestCase.test_assemble_app_template_falls_back_to_image_when_share_image_missing |
| console.app-version.snapshot-source-version-dedup | 快照去重保留组件库来源版本变化 | active | regression | console.services.app_version_service.AppVersionService.create_snapshot | console/tests/app_version_test.py::AppVersionSnapshotSourceVersionTests |
| console.app-version.snapshots | App Version Snapshots | active | regression | console.services.mcp_query_service.call_tool[console.app-version.snapshots] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_list_app_version_snapshots_returns_versions |
| console.app-version.target-app-name-schema | create_app_from_snapshot_version 工具暴露目标应用名约束 | active | regression | console.services.mcp_query_service.list_tools[console.app-version.target-app-name-schema] | console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_create_app_from_snapshot_version_tool_exposes_target_app_name_constraints |
| console.app-version.view-diff | 查看应用版本差异详情 | active | regression | console.services.app_version_service._build_component_diff_details | console/tests/app_version_test.py::AppVersionServiceDiffSummaryTestCase<br>console/tests/app_version_test.py::AppVersionServiceComponentDiffDetailTestCase |
| console.app.batch-component-operation | 批量操作应用组件 | active | regression | console.services.mcp_query_service.call_tool[rainbond_operate_app] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_operate_app_calls_batch_operations |
| console.app.check-yaml | 校验 YAML 创建应用 | active | regression | console.services.mcp_query_service.call_tool[rainbond_check_yaml_app] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_check_yaml_app_returns_compose_check_info |
| console.app.close-all | 关闭团队下所有组件 | active | regression | console.services.mcp_query_service.call_tool[rainbond_close_apps] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_close_apps_calls_batch_action |
| console.app.copy | 复制应用组件到目标应用 | active | regression | console.services.mcp_query_service.call_tool[rainbond_copy_app] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_copy_app_returns_target_app_and_gateway_rules |
| console.app.copy-info | 获取应用复制信息 | active | regression | console.services.mcp_query_service.call_tool[rainbond_get_copy_app_info] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_copy_app_info_returns_services |
| console.app.copy-services-guard | 应用复制时拦截无效的 services 参数 | active | regression | console.services.mcp_query_service.copy_app | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_copy_app_rejects_non_list_services |
| console.app.create | 创建应用 | active | regression | console.services.mcp_query_service.call_tool[rainbond_create_app] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_app_calls_group_service<br>console/tests/mcp_create_app_enterprise_test.py::MCPCreateAppEnterpriseTests |
| console.app.create-from-yaml | 从 YAML 创建应用 | active | regression | console.services.mcp_query_service.call_tool[rainbond_create_app_from_yaml] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_app_from_yaml_creates_compose_record |
| console.app.create-k8s-name-autogen | 创建应用时自动生成 k8s_app 名称 | active | regression | console.services.mcp_query_service.call_tool[console.app.create-k8s-name-autogen] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_app_generates_k8s_app_when_empty<br>console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_app_generates_k8s_app_for_non_ascii_app_name<br>console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_app_normalizes_mixed_case_app_name<br>console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_app_appends_suffix_when_generated_name_taken_in_console<br>console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_app_retries_with_suffix_on_region_side_duplicate<br>console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_app_does_not_retry_explicit_k8s_app_on_duplicate |
| console.app.create-k8s-name-duplicate | App Create K8s Name Duplicate | active | regression | console.services.mcp_query_service.call_tool[console.app.create-k8s-name-duplicate] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_app_exposes_structured_k8s_app_duplicate_error |
| console.app.delete | 删除应用及隐藏快照模板 | active | regression | console.services.group_service._delete_app | console/tests/group_service_test.py::GroupServiceDeleteAppTestCase |
| console.app.delete-component-failure-guard | Preserve applications when component deletion fails | active | regression | console.services.group_service.batch_delete_app_services | console/tests/group_service_test.py::GroupServiceDeleteComponentFailureGuardTestCase |
| console.app.delete-confirmation-guard | 阻止无效的应用删除确认 | active | regression | console.services.mcp_query_service.call_tool[rainbond_delete_app] | console/tests/mcp_query_service_test.py::MCPQueryServiceDeleteAppTests.test_delete_app_rejects_invalid_confirmation_token |
| console.app.delete-shared-orchestration | 共享完整应用删除编排 | active | regression | console.services.application_delete_service.ApplicationDeleteService.delete_app | console/tests/mcp_app_delete_parity_test.py::ApplicationDeleteServiceTests |
| console.app.delete-with-confirmation | 确认后删除应用 | active | regression | console.services.mcp_query_service.call_tool[rainbond_delete_app] | console/tests/mcp_query_service_test.py::MCPQueryServiceDeleteAppTests.test_delete_app_requires_confirmation_then_delete |
| console.app.delete-with-resources | Delete applications with attached resources | active | regression | console.services.group_service.delete_app_with_resources | console/tests/group_service_test.py::GroupServiceDeleteAppWithResourcesTestCase |
| console.app.detail | 查看应用详情 | active | regression | console.services.mcp_query_service.call_tool[rainbond_get_app_detail] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_app_detail_returns_status_and_counts |
| console.app.export-metadata | 生成应用导出元数据 | active | regression | console.services.app_import_and_export_service.AppExportService._AppExportService__get_app_metata | console/tests/app_import_and_export_service_test.py::AppExportServiceMetadataTestCase |
| console.app.get-yaml-check-result | 查看 YAML 应用校验结果 | active | regression | console.services.mcp_query_service.call_tool[rainbond_get_yaml_app_check_result] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_yaml_app_check_result_returns_services |
| console.app.install-from-market | 从市场安装应用 | active | regression | console.services.mcp_query_service.call_tool[rainbond_install_app_by_market] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_install_app_by_market_calls_market_service |
| console.app.list-team-apps | 查询团队应用列表 | active | regression | console.services.mcp_query_service.call_tool[rainbond_get_team_apps] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_team_apps_returns_app_list |
| console.app.monitor-range | 查询应用监控区间数据 | active | regression | console.services.mcp_query_service.call_tool[rainbond_query_app_monitor_range] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_query_app_monitor_range_returns_stringified_series |
| console.app.monitor-range-default-step | 监控区间查询默认步长为 60 秒 | active | regression | console.services.mcp_query_service.query_app_monitor_range | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_query_app_monitor_range_defaults_step_to_60 |
| console.app.monitor-summary | 查询应用监控概览 | active | regression | console.services.mcp_query_service.call_tool[rainbond_query_app_monitor] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_query_app_monitor_returns_monitor_items |
| console.app.monitor-summary-outer-only | 应用监控概览仅统计对外端口组件 | active | regression | console.services.mcp_query_service.query_app_monitor | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_query_app_monitor_filters_to_outer_services_when_requested |
| console.app.restart-component-operation | operate_app 重启映射到批量操作 | active | regression | console.services.mcp_query_service.call_tool[console.app.restart-component-operation] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_operate_app_restart_calls_batch_action |
| console.app.upgrade | 升级应用版本 | active | regression | console.services.mcp_query_service.call_tool[rainbond_upgrade_app] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_upgrade_app_calls_upgrade_service_and_returns_latest_items |
| console.auth.get-user-no-legacy-middleware | 解析会话用户时不访问已废弃的 MIDDLEWARE_CLASSES | active | regression | console.services.auth.get_user | console/tests/auth_get_user_test.py::GetUserNoLegacyMiddlewareTests.test_returns_user_without_touching_middleware_classes<br>console/tests/auth_get_user_test.py::GetUserNoLegacyMiddlewareTests.test_returns_anonymous_user_when_no_session |
| console.build-env.duplicate-update | 重复构建环境变量统一更新 | active | regression | console.repositories.app_config.TenantServiceEnvVarRepository.update_or_create_env_var | console/tests/app_config_test.py::TenantServiceEnvVarRepositoryTests.test_update_or_create_env_var_updates_all_duplicate_rows<br>console/tests/app_config_test.py::TenantServiceEnvVarRepositoryTests.test_update_or_create_env_var_creates_row_when_no_match_exists |
| console.build-source.clear-oauth-on-explicit-git-switch | Clear stale OAuth binding when switching to Git authentication | active | regression | BuildSourceinfo.put and MCPQueryService.update_component_build_source | console/tests/source_auth_switch_test.py::SourceAuthSwitchTests |
| console.build-source.empty-architectures | 集群架构为空时构建源查询正常返回 | active | regression | console.views.app_overview.BuildSourceinfo.get | console/tests/buildsource_arch_test.py::BuildSourceArchTests |
| console.build-source.preserve-source-type | OAuth构建源更新保持Git类型并兼容普通源码 | active | regression | console.views.app_overview.BuildSourceinfo.put | console/tests/buildsource_update_test.py::BuildSourceUpdateTests |
| console.build-source.single-transaction-boundary | 构建源更新使用单一事务边界 | active | regression | console.views.app_overview.BuildSourceinfo.put | console/tests/buildsource_transaction_test.py::BuildSourceTransactionTests.test_build_source_update_uses_atomic_rollback_without_manual_savepoints |
| console.cache.atomic-increment | Atomic expiring cache increment | active | regression | console.utils.cache.Cache.increment | console/tests/utils/cache_test.py::CacheAtomicIncrementTests |
| console.cache.capacity-guard | 内存缓存达到容量上限时拒绝或复用缓存槽位 | active | regression | console.utils.cache.Cache._memory_set | console/tests/utils/cache_test.py::CacheMemoryTests.test_memory_cache_refuses_new_key_when_full_without_expired_entries |
| console.cache.expired-eviction | 在访问时清理已过期的内存缓存项 | active | regression | console.utils.cache.Cache._memory_get | console/tests/utils/cache_test.py::CacheMemoryTests.test_memory_cache_evicts_expired_entry_on_get |
| console.cache.expired-eviction-count | 返回清理过期缓存时移除的条目数量 | active | regression | console.utils.cache.Cache._remove_expired_key | console/tests/utils/cache_test.py::CacheMemoryTests.test_remove_expired_key_returns_removed_count |
| console.cache.memory-store-and-expire | 在内存模式下于过期前返回缓存值 | active | regression | console.utils.cache.Cache.get | console/tests/utils/cache_test.py::CacheMemoryTests.test_memory_cache_returns_value_before_expiration |
| console.cache.redis-backend-read-write | 启用 redis 时将缓存读写委托给 redis 后端 | active | regression | console.utils.cache.Cache.get | console/tests/utils/cache_test.py::CacheMemoryTests.test_cache_delegates_get_and_set_to_redis_backend |
| console.cache.redis-client-config | 根据环境配置初始化 redis 缓存客户端 | active | regression | console.utils.cache.Cache.__init__ | console/tests/utils/cache_test.py::CacheMemoryTests.test_cache_initializes_redis_client_from_env |
| console.cache.redis-enabled-flag | 在存在 REDIS_HOST 时启用 redis 缓存模式 | active | regression | console.utils.cache.Cache.enable_redis | console/tests/utils/cache_test.py::CacheMemoryTests.test_enable_redis_follows_env |
| console.cache.redis-read-error | 吞掉 redis 读取异常并回落为空结果 | active | regression | console.utils.cache.Cache._redis_get | console/tests/utils/cache_test.py::CacheMemoryTests.test_redis_get_swallow_exception |
| console.cache.redis-write-error | 吞掉 redis 写入异常且不打断调用方 | active | regression | console.utils.cache.Cache._redis_set | console/tests/utils/cache_test.py::CacheMemoryTests.test_redis_set_swallow_exception |
| console.cache.update-existing-at-capacity | 即使内存缓存已满也允许更新已有缓存项 | active | regression | console.utils.cache.Cache._memory_set | console/tests/utils/cache_test.py::CacheMemoryTests.test_memory_cache_updates_existing_key_when_full |
| console.captcha.rendering | Render valid CAPTCHA PNG with private session and no cache | active | regression | console.captcha.captcha_code.CaptchaView.get | console/tests/jwt_token_view_test.py::CaptchaViewSecurityTests |
| console.cert.expired-reject | 在证书有效性检查中拒绝已过期证书 | active | regression | console.utils.certutil.cert_is_effective | console/tests/utils/certutil_test.py::CertUtilTests.test_cert_is_effective_rejects_expired_cert |
| console.cert.invalid-private-key | 在证书校验中拒绝无效私钥 | active | regression | console.utils.certutil.cert_is_effective | console/tests/utils/certutil_test.py::CertUtilTests.test_cert_is_effective_rejects_invalid_private_key |
| console.cert.key-format-compatibility | Match equivalent private key encodings and reject public-only input | active | regression | console.utils.certutil.cert_is_effective | console/tests/utils/certutil_test.py::CertUtilTests.test_cert_is_effective_matches_equivalent_private_key_encodings<br>console/tests/utils/certutil_test.py::CertUtilTests.test_cert_is_effective_rejects_a_public_key_without_private_material |
| console.cert.key-match | 校验证书与私钥是否匹配且有效 | active | regression | console.utils.certutil.cert_is_effective | console/tests/utils/certutil_test.py::CertUtilTests.test_cert_is_effective |
| console.cert.san-parse | 从扩展字符串中解析证书的 SAN 域名与 IP | active | regression | console.utils.certutil.parse_subject_alt_names | console/tests/utils/certutil_test.py::CertUtilTests.test_parse_subject_alt_names |
| console.cert.summary | 汇总证书 SAN、签发方与过期信息 | active | regression | console.utils.certutil.analyze_cert | console/tests/utils/certutil_test.py::CertUtilTests.test_analyze_cert |
| console.cert.utc-to-local | 将证书 UTC 时间戳转换为本地时间字符串 | active | regression | console.utils.certutil.utc2local | console/tests/utils/certutil_test.py::CertUtilTests.test_utc2local |
| console.cleanup.cloud-template-reference | 云端市场临时模板安装与升级引用保护 | active | regression | console.services.cleanup_retirement.lock_template_use | console/tests/cleanup_retirement_test.py::RetirementGuardTests.test_cloud_template_use_does_not_require_local_market_rows<br>console/tests/market_app_service_test.py::MarketAppServiceTelemetryTests.test_cloud_install_protects_transient_template_without_local_market_row<br>console/tests/cleanup_installation_test.py::CleanupInstallationLifecycleTests.test_upgrade_configures_before_replacing_pods<br>console/tests/platform_plugin_first_deploy_test.py::PlatformPluginFirstDeployTrackingTests.test_install_platform_plugin_reports_first_deploy_tracking |
| console.cleanup.coordination-signature | 协调签名绑定范围与原始请求 | active | regression | console.services.cleanup_core_bridge.verify_core_request | console/tests/cleanup_core_bridge_test.py::CleanupCoreBridgeTests.test_signature_binds_scope_path_time_and_exact_body |
| console.cleanup.coordination-upstream | 协调请求严格校验证书且不自动重放 | active | regression | www.apiclient.regionapi.RegionInvokeApi.cleanup_proxy_request | console/tests/cleanup_core_bridge_test.py::CleanupCoreForwardingTests.test_forwarder_uses_verified_tls_without_retries_or_caller_headers |
| console.cleanup.coordination-view | 仅转发安装实例签名的协调请求 | active | regression | console.views.cleanup_core_bridge.CleanupCoreBridgeView.post | console/tests/cleanup_core_bridge_test.py::CleanupCoreForwardingTests.test_view_rejects_browser_credentials_and_forwards_only_signed_envelopes |
| console.cleanup.system-coordination-key | Independent scoped system coordination identity | active | unit | resolve_system_coordination_key | console/tests/cleanup_system_coordination_test.py |
| console.cleanup.system-coordination-upgrade-preflight | Fail closed on missing system identity only for enabled coordinator upgrades | active | regression | console.services.cleanup_system_coordination.preflight_system_coordination | console/tests/cleanup_system_coordination_test.py::SystemCoordinationKeyTests.test_upgrade_preflight_skips_identity_only_when_not_enabled<br>console/tests/cleanup_system_coordination_test.py::SystemCoordinationKeyTests.test_upgrade_preflight_checks_scoped_projected_identity_without_returning_key<br>console/tests/cleanup_system_coordination_test.py::SystemCoordinationKeyTests.test_upgrade_preflight_rejects_missing_and_invalid_identity_with_safe_steps<br>console/tests/cleanup_system_coordination_test.py::SystemCoordinationKeyTests.test_upgrade_preflight_redacts_repository_failure<br>console/tests/cleanup_system_coordination_test.py::SystemCoordinationKeyTests.test_upgrade_preflight_requires_explicit_trusted_enablement |
| console.cleanup.upload-chunk-retirement-bridge | Validate enterprise ownership and exact Core receipt for upload chunk retirement | active | regression | retire_upload_chunks | console/tests/cleanup_retirement_test.py::RetirementGuardTests.test_upload_chunk_retirement_is_enterprise_scoped_and_checks_exact_core_receipt<br>console/tests/cleanup_retirement_test.py::RetirementGuardTests.test_region_client_uses_only_fixed_upload_delete_path |
| console.cleanup.upload-current-source-references | Protect upload packages referenced by current regional component sources | active | regression | current_package_reference_events | console/tests/cleanup_upload_inventory_test.py::UploadInventoryTests.test_current_component_package_paths_add_positive_protection_only<br>console/tests/cleanup_upload_inventory_test.py::UploadInventoryTests.test_current_reference_query_is_region_scoped_and_bounded |
| console.cleanup.upload-inventory-scope | Derive upload event inventory from enterprise and region ownership | active | regression | GET cleanup inventory kind=uploads | console/tests/cleanup_upload_inventory_test.py::UploadInventoryTests.test_console_derives_event_scope_from_enterprise_and_region |
| console.cleanup.upload-package-size-projection | Keep package and chunk sizes separate without counting events twice | active | regression | upload_resources | console/tests/cleanup_upload_inventory_test.py::UploadInventoryTests.test_package_size_is_separate_from_chunks_and_event_is_unique |
| console.cleanup.upload-size-projection | Preserve actual upload sizes without granting deletion | active | regression | upload_resources | console/tests/cleanup_upload_inventory_test.py::UploadInventoryTests.test_actual_size_and_unavailable_measurements_remain_distinct |
| console.cleanup.writer-runtime-announcement | Announce only verified Console Pod identity through the private Region client | active | regression | console.services.cleanup_writer_registration.announce_console_writer | console/tests/cleanup_writer_registration_test.py |
| console.cnb-build.api-authority | Console uses prepared API CNB inventory and selected image evidence | active | regression | console.services.service_services.BaseService._get_cnb_version_policy | console/tests/cnb_authoritative_runtime_test.py::CNBAPIAuthorityTests<br>console/tests/buildsource_info_test.py::BuildSourceInfoServiceTests.test_slug_build_info_does_not_depend_on_cnb_readiness |
| console.cnb-build.architecture-transport | Pass CNB component architecture through the existing language endpoint | active | regression | www.apiclient.regionapi.RegionInvokeApi.get_lang_version | console/tests/cnb_authoritative_runtime_test.py::CNBAPIAuthorityTests.test_region_language_helper_passes_target_architecture_to_existing_endpoint<br>console/tests/cnb_authoritative_runtime_test.py::CNBAPIAuthorityTests.test_region_http_client_encodes_optional_architecture |
| console.cnb-build.auto-set-build-type | 根据构建参数自动设置 CNB 构建类型 | active | regression | console.utils.cnb_build.has_cnb_build_params | console/tests/cnb_build_test.py::BuildTypeAutoSetTestCase.test_auto_set_build_type_cnb_for_node_language |
| console.cnb-build.detect-build-params | 识别 CNB 构建参数 | active | regression | console.utils.cnb_build.has_cnb_build_params | console/tests/cnb_build_test.py::CNBParamsDetectionTestCase.test_node_language_detects_cnb_params<br>console/tests/cnb_build_test.py::CNBParamsDetectionTestCase.test_non_cnb_language_ignores_stale_cnb_params<br>console/tests/cnb_build_test.py::CNBParamsDetectionTestCase.test_empty_build_env_dict_has_no_cnb_params<br>console/tests/cnb_build_test.py::CNBParamsDetectionTestCase.test_each_supported_cnb_param_is_detected_for_node_language |
| console.cnb-build.detect-supported-language | 识别支持 CNB 的构建语言 | active | regression | console.utils.cnb_build.is_cnb_language | console/tests/cnb_build_test.py::CNBLanguageDetectionTestCase.test_nodejs_language_is_cnb<br>console/tests/cnb_build_test.py::CNBLanguageDetectionTestCase.test_static_language_is_cnb |
| console.cnb-build.framework-output-contract | 生成框架输出目录约定 | active | regression | console.utils.cnb_build.extract_cnb_envs_from_runtime_info | console/tests/cnb_build_test.py::RuntimeInfoExtractTestCase.test_extract_known_framework_output_dir_examples |
| console.cnb-build.generate-runtime-envs | 根据运行时识别结果生成 CNB 环境变量 | active | regression | console.utils.cnb_build.extract_cnb_envs_from_runtime_info | console/tests/cnb_build_test.py::RuntimeInfoExtractTestCase.test_extract_nodejs_cnb_envs_from_runtime_info<br>console/tests/cnb_build_test.py::RuntimeInfoExtractTestCase.test_extract_static_framework_contract |
| console.cnb-build.ignore-unsupported-runtime-info | 忽略不支持语言的 CNB 运行时信息 | active | regression | console.utils.cnb_build.extract_cnb_envs_from_runtime_info | console/tests/cnb_build_test.py::RuntimeInfoExtractTestCase.test_java_runtime_info_does_not_generate_cnb_envs<br>console/tests/cnb_build_test.py::RuntimeInfoExtractTestCase.test_static_runtime_info_without_framework_has_no_extra_cnb_envs |
| console.cnb-build.keep-non-cnb-build-type | 对不支持语言不自动设置 CNB 构建类型 | active | regression | console.utils.cnb_build.has_cnb_build_params | console/tests/cnb_build_test.py::BuildTypeAutoSetTestCase.test_do_not_auto_set_build_type_for_java_language |
| console.cnb-build.preserve-supported-envs | 保留支持语言的 CNB 环境变量 | active | regression | console.utils.cnb_build.sanitize_build_env_dict_for_language | console/tests/cnb_build_test.py::BuildEnvSanitizeTestCase.test_node_build_envs_preserve_cnb_markers<br>console/tests/cnb_build_test.py::BuildEnvSanitizeTestCase.test_static_build_envs_preserve_cnb_markers<br>console/tests/cnb_build_test.py::BuildEnvSanitizeTestCase.test_node_build_envs_preserve_common_mirror_fields<br>console/tests/cnb_build_test.py::BuildEnvSanitizeTestCase.test_node_build_envs_preserve_known_node_versions |
| console.cnb-build.reject-unsupported-language | 拒绝不支持 CNB 的构建语言 | active | regression | console.utils.cnb_build.is_cnb_language | console/tests/cnb_build_test.py::CNBLanguageDetectionTestCase.test_java_language_is_not_cnb<br>console/tests/cnb_build_test.py::CNBLanguageDetectionTestCase.test_dockerfile_node_language_is_not_cnb |
| console.cnb-build.sanitize-unsupported-envs | 清理非支持语言中的陈旧 CNB 环境变量 | active | regression | console.utils.cnb_build.sanitize_build_env_dict_for_language | console/tests/cnb_build_test.py::BuildEnvSanitizeTestCase.test_java_build_envs_strip_stale_cnb_markers<br>console/tests/cnb_build_test.py::BuildEnvSanitizeTestCase.test_java_build_envs_strip_runtime_aliases_used_by_builder<br>console/tests/cnb_build_test.py::BuildEnvSanitizeTestCase.test_non_cnb_languages_strip_stale_cnb_markers |
| console.cnb-build.static-runtime-independent | 纯静态项目保存及构建不依赖 Node 运行时版本 | active | regression | console.utils.cnb_build.reconcile_cnb_runtime_envs | console/tests/cnb_default_consistency_test.py::CNBStaticRuntimeTests<br>console/tests/cnb_default_entrypoints_test.py::CNBDefaultEntrypointTests.test_static_build_submission_does_not_persist_a_node_runtime |
| console.cnb.architecture-policy | Preserve verified CNB architecture capabilities and component target | active | regression | console.utils.cnb_build.build_cnb_version_policy | console/tests/cnb_architecture_policy_test.py::CNBArchitecturePolicyTests<br>console/tests/buildsource_info_test.py::BuildSourceInfoServiceTests.test_service_architecture_is_attached_to_region_cnb_capability |
| console.code-webhook.null-commit-message | 处理代码仓库 Webhook 空提交消息 | active | regression | console.views.webhook.commit_message_matches_deploy_keyword | console/tests/webhook_test.py::ImageWebhookPayloadTestCase.test_null_commit_message_does_not_match_deploy_keyword |
| console.component-batch-action.missing-app | 未分组组件仍可执行批量操作 | active | regression | console.views.app_manage.BatchActionView.post | console/tests/batch_action_view_test.py::BatchActionViewTestCase.test_post_keeps_batch_action_successful_when_component_has_no_app |
| console.component-build.serializable-failure-response | 组件构建失败响应可序列化 | active | regression | console.views.app_create.app_build.AppBuild.post | console/tests/app_build_first_deploy_test.py::AppBuildFirstDeployTrackingTests.test_app_build_serializes_unexpected_deploy_error_message |
| console.component-check.duplicate-port-noise | 组件检测重复端口按预期处理 | active | regression | console.services.app_check_service.AppCheckService.update_service_check_info | console/tests/app_check_service_build_strategy_test.py::AppCheckServiceBuildStrategyTests.test_update_service_check_info_logs_duplicate_detected_port_as_info |
| console.component-delete.idempotent-record | 幂等保存组件删除记录 | active | regression | console.repositories.app.TenantServiceDeleteRepository.create_delete_service | console/tests/app_manage_test.py::AppManageDeleteRecordIdempotencyTests.test_create_delete_service_updates_existing_record_for_repeated_delete |
| console.component-delete.missing-app-relation | 删除缺少应用关系的组件 | active | regression | console.services.app_actions.app_manage.AppManageService.get_app_by_service | console/tests/app_manage_test.py::AppManageDeleteRecordIdempotencyTests.test_get_app_by_service_returns_none_when_group_relation_is_missing |
| console.component-delete.normal-without-recycle | 正常删除目标组件且保留旧回收历史 | active | regression | console.services.app_actions.app_manage.AppManageService.delete | console/tests/component_delete_semantics_test.py::NormalComponentDeletionTests |
| console.component-delete.region-payload-isolation | 区域删除参数不写入数据库记录 | active | regression | console.services.app_actions.app_manage.AppManageService._build_delete_record_data | console/tests/app_manage_test.py::AppManageDeleteRecordIdempotencyTests.test_delete_record_payload_excludes_region_only_fields_for_incomplete_service |
| console.component-delete.removed-recycle-http | 移除回收入口并保留虚拟机快照恢复路由 | active | regression | /console/teams/{team}/recycle-bin | console/tests/component_delete_semantics_test.py::RemovedRecycleEndpointTests |
| console.component-delete.skip-incomplete-backup | 未完成组件删除跳过回收记录并保留清理 | active | regression | console.services.app_actions.app_manage.AppManageService._truncate_service | console/tests/app_manage_test.py::AppManageIncompleteVMCleanupTests.test_incomplete_cleanup_skips_backup_and_removes_component_relations<br>console/tests/app_manage_test.py::AppManageIncompleteVMCleanupTests.test_complete_cleanup_preserves_backup_and_transient_lock_retry |
| console.component-env.delete-missing-404 | 删除不存在的环境变量时返回受控 404 | active | regression | console.services.app_config.env_service.AppEnvVarService.delete_env_by_env_id | console/tests/app_env_service_test.py::TenantServiceEnvVarRepositoryUpdateTestCase.test_404_lookup_rejects_non_numeric_environment_id_before_querying<br>console/tests/app_env_service_test.py::AppEnvVarServiceUpdateTestCase.test_delete_env_by_env_id_uses_404_aware_lookup_and_returns_deleted_env |
| console.component-env.field-length-validation | 持久化前校验环境变量字段长度 | active | regression | console.services.app_config.env_service.AppEnvVarService.add_service_env_var | console/tests/app_env_service_test.py::AppEnvVarServiceUpdateTestCase.test_add_env_rejects_overlong_description_before_region_or_database_write |
| console.component-recycle.original-vm-recovery | 回收站原虚拟机恢复与安全删除 | retired | integration | /console/teams/{team}/recycle-bin | console/tests/component_recycle_recovery_test.py::ComponentRecycleRecoveryTests |
| console.component-type.daemonset | DaemonSet 组件类型支持 | active | regression | console.enum.component_enum.ComponentType | console/tests/app_manage_test.py::ComponentDaemonSetSupportTests.test_daemonset_component_type_is_supported<br>console/tests/app_manage_test.py::ComponentDaemonSetSupportTests.test_extend_method_name_supports_daemonset<br>console/tests/app_manage_test.py::ComponentDaemonSetSupportTests.test_change_service_type_blocks_daemonset_transition |
| console.component.autoscaler-invalid-metrics | manage_component_autoscaler 在调用服务前拒绝不完整指标 | active | regression | console.services.mcp_query_service.call_tool[console.component.autoscaler-invalid-metrics] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_manage_component_autoscaler_create_rejects_incomplete_metric_before_service_call |
| console.component.autoscaler-summary | 查看组件伸缩概览 | active | regression | console.services.mcp_query_service.call_tool[rainbond_manage_component_autoscaler] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_manage_component_autoscaler_summary_returns_rules_and_records |
| console.component.build | 检测成功后构建组件 | active | regression | console.services.mcp_query_service.call_tool[rainbond_build_component] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_build_component_builds_checked_component |
| console.component.build-component-schema | Component Build Component Schema | active | regression | console.services.mcp_query_service.call_tool[console.component.build-component-schema] | console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_build_component_tool_schema_exposes_build_info_guidance |
| console.component.build-env-preserve-source-build-state | Component Build Env Preserve Source Build State | active | regression | console.services.mcp_query_service.call_tool[console.component.build-env-preserve-source-build-state] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_manage_component_envs_replace_build_envs_preserves_source_build_state |
| console.component.build-logs | Component Build Logs | active | regression | console.services.mcp_query_service.call_tool[console.component.build-logs] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_component_build_logs_returns_event_log_items |
| console.component.build-source-get | Component Build Source Get | active | regression | console.services.mcp_query_service.call_tool[console.component.build-source-get] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_component_build_source_returns_sanitized_summary |
| console.component.build-source-update | Component Build Source Update | active | regression | console.services.mcp_query_service.call_tool[console.component.build-source-update] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_update_component_build_source_updates_source_code_fields |
| console.component.build-source-update-image-cmd | 构建源更新保留/设置镜像启动命令 | active | regression | console.services.mcp_query_service.call_tool[console.component.build-source-update-image-cmd] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_update_component_build_source_keeps_cmd_when_omitted_on_image_update<br>console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_update_component_build_source_sets_cmd_and_syncs_docker_cmd |
| console.component.change-image | 修改组件镜像 | active | regression | console.services.mcp_query_service.call_tool[rainbond_change_component_image] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_change_component_image_updates_service_fields |
| console.component.check-result | 获取组件构建检测结果 | active | regression | console.services.mcp_query_service.call_tool[rainbond_get_component_check_result] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_component_check_result_saves_detection_result |
| console.component.check-start | 启动组件检测 | active | regression | console.services.mcp_query_service.call_tool[rainbond_check_component] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_check_component_starts_check_flow |
| console.component.connection-env-create | 创建组件连接环境变量 | active | regression | console.services.mcp_query_service.call_tool[rainbond_manage_component_connection_envs#create] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_manage_component_connection_envs_create_uses_outer_scope |
| console.component.connection-env-summary | 查看组件连接环境变量 | active | regression | console.services.mcp_query_service.call_tool[rainbond_manage_component_connection_envs#summary] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_manage_component_connection_envs_summary_returns_outer_envs |
| console.component.create-from-image | 从镜像创建组件 | active | regression | console.services.mcp_query_service.call_tool[rainbond_create_component] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_component_calls_console_services |
| console.component.create-from-image-direct | 通过镜像入口创建组件 | active | regression | console.services.mcp_query_service.create_component_from_image | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_component_from_image_uses_existing_image_flow |
| console.component.create-from-package | 从制品包创建组件 | active | regression | console.services.package_component_service.auto_create_component | console/tests/package_component_service_test.py::PackageComponentServiceTests |
| console.component.create-from-package-upload | 通过上传制品包创建组件 | active | regression | console.services.mcp_query_service.create_component_from_package | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_component_from_package_calls_aggregated_package_service |
| console.component.create-from-source | 从源码创建组件 | active | regression | console.services.source_component_service.auto_create_component | console/tests/source_component_service_test.py::SourceComponentServiceTests |
| console.component.create-from-source-generic-git | 通过通用 Git 源码创建组件 | active | regression | console.services.mcp_query_service.create_component_from_source | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_component_from_source_allows_generic_git_code_from |
| console.component.create-from-source-guided | 通过引导式源码配置创建组件 | active | regression | console.services.mcp_query_service.create_component_from_source | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_component_from_source_calls_aggregated_source_service |
| console.component.create-from-source-prefer-dockerfile | Component Create From Source Prefer Dockerfile | active | regression | console.services.mcp_query_service.call_tool[console.component.create-from-source-prefer-dockerfile] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_component_from_source_passes_prefer_dockerfile_flag |
| console.component.default-resource-spec | 组件创建工具暴露默认资源规格指引 | active | regression | console.services.mcp_query_service.list_tools[console.component.default-resource-spec] | console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_component_creation_tools_expose_default_resource_guidance |
| console.component.delete | 删除组件 | active | regression | console.services.mcp_query_service.call_tool[rainbond_delete_component] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_delete_component_calls_app_manage_delete |
| console.component.delete-dependency-conflict | 删除组件返回结构化依赖冲突原因 | active | regression | console.services.mcp_query_service.call_tool[rainbond_delete_component#conflict] | console/tests/mcp_query_error_contract_test.py::MCPComponentContextErrorTests.test_delete_component_dependency_conflict_returns_structured_reason<br>console/tests/mcp_query_error_contract_test.py::MCPComponentContextErrorTests.test_delete_component_running_conflict_is_non_retryable |
| console.component.dependency-add | 添加组件依赖 | active | regression | console.services.mcp_query_service.call_tool[rainbond_manage_component_dependency#add] | console/tests/mcp_query_dependency_ops_test.py::MCPQueryDependencyOpsTests.test_add_single_dependency_success<br>console/tests/mcp_query_dependency_ops_test.py::MCPQueryDependencyOpsTests.test_add_single_dependency_requires_open_inner |
| console.component.dependency-add-batch | 批量添加组件依赖 | active | regression | console.services.mcp_query_service.call_tool[rainbond_manage_component_dependency#add-batch] | console/tests/mcp_query_dependency_ops_test.py::MCPQueryDependencyOpsTests.test_add_batch_dependencies_success |
| console.component.dependency-add-reverse | 添加反向组件依赖 | active | regression | console.services.mcp_query_service.call_tool[rainbond_manage_component_dependency#add_reverse] | console/tests/mcp_query_dependency_ops_test.py::MCPQueryDependencyOpsTests.test_add_reverse_dependencies_success |
| console.component.dependency-delete | 删除组件依赖 | active | regression | console.services.mcp_query_service.call_tool[rainbond_manage_component_dependency#delete] | console/tests/mcp_query_dependency_ops_test.py::MCPQueryDependencyOpsTests.test_delete_dependency_success |
| console.component.dependency-summary | 查看组件依赖概览 | active | regression | console.services.mcp_query_service.call_tool[rainbond_manage_component_dependency] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_manage_component_dependency_summary_returns_dependency_snapshot |
| console.component.detail | 查询组件详情 | active | regression | console.services.mcp_query_service.call_tool[rainbond_get_component_detail] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_component_detail_returns_status_and_access_infos |
| console.component.env-batch-guard | 批量保存组件环境变量时拦截无效参数 | active | regression | console.services.mcp_query_service.update_component_envs | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_update_component_envs_rejects_invalid_payload |
| console.component.env-batch-save | 批量保存组件环境变量 | active | regression | console.services.mcp_query_service.update_component_envs | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_update_component_envs_calls_env_service |
| console.component.env-create | 创建组件环境变量 | active | regression | console.services.mcp_query_service.call_tool[rainbond_manage_component_envs#create] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_manage_component_envs_create_defaults_scope_to_inner |
| console.component.env-scope-default | 将环境变量作用域默认归一为内网 | active | regression | console.services.mcp_query_service._normalize_env_scope | console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_normalize_env_scope_defaults_to_inner |
| console.component.env-summary | 查看组件环境变量概览 | active | regression | console.services.mcp_query_service.call_tool[rainbond_manage_component_envs] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_manage_component_envs_summary_returns_env_snapshots |
| console.component.env-update | 批量更新组件环境变量 | active | regression | console.services.mcp_query_service.call_tool[rainbond_manage_component_envs#upsert] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_manage_component_envs_upsert_only_uses_inner_envs |
| console.component.env-upsert-single-item | Component Env Upsert Single Item | active | regression | console.services.mcp_query_service.call_tool[console.component.env-upsert-single-item] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_manage_component_envs_upsert_accepts_single_item_shape |
| console.component.events | 查询组件事件 | active | regression | console.services.mcp_query_service.call_tool[rainbond_get_component_events] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_component_events_returns_paginated_events |
| console.component.extend-method-upsert | 按组件版本覆盖保存伸缩规则配置 | active | regression | console.repositories.app_config.ServiceExtendRepository | console/tests/app_config_test.py::ServiceExtendRepositoryTests.test_create_extend_method_replaces_existing_version_record<br>console/tests/app_config_test.py::ServiceExtendRepositoryTests.test_get_extend_method_by_service_uses_latest_record<br>console/tests/app_config_test.py::ServiceExtendRepositoryTests.test_bulk_create_or_update_replaces_existing_version_records_by_business_key |
| console.component.horizontal-scale | 水平伸缩组件 | active | regression | console.services.mcp_query_service.call_tool[rainbond_horizontal_scale_component] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_horizontal_scale_component_calls_app_manage_service |
| console.component.legacy-recycle-records | 只读兼容已有回收历史记录 | active | regression | console.repositories.app.ServiceRecycleBinRepository.get_team_trash_services | console/tests/service_recycle_fields_test.py::LegacyRecycleRecordReadTests |
| console.component.list | 查看应用组件列表 | active | regression | console.services.mcp_query_service.call_tool[rainbond_query_components] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_query_components_uses_existing_service_repo_method |
| console.component.logs | 查看组件日志 | active | regression | console.services.mcp_query_service.call_tool[rainbond_get_component_logs] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_component_logs_returns_component_logs |
| console.component.logs-console-shape | 兼容控制台风格实例结构读取日志 | active | regression | console.services.mcp_query_service.get_component_logs console pod shape fallback | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_component_logs_service_supports_console_style_pod_shape |
| console.component.logs-container | 按指定容器读取组件日志 | active | regression | console.services.mcp_query_service.get_component_logs[action=container] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_component_logs_returns_container_logs |
| console.component.logs-fallback | 读取组件日志时自动回退到实例容器 | active | regression | console.services.mcp_query_service.get_component_logs fallback selection | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_component_logs_service_falls_back_to_first_pod_container |
| console.component.logs-no-instance | 无运行实例时拒绝查询组件日志 | active | regression | console.services.mcp_query_service.get_component_logs | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_component_logs_rejects_when_no_runtime_instance_found |
| console.component.logs-parse-sse | 解析组件日志 SSE 数据 | active | regression | console.services.mcp_query_service._parse_component_log_line | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_parse_component_log_line_handles_sse_prefix |
| console.component.mount-request-validation | Reject empty or malformed component mount requests | active | regression | POST /console/teams/{tenantName}/apps/{serviceAlias}/mnt | console/tests/app_mnt_consistency_test.py::AppMntViewConsistencyTests::test_post_rejects_empty_mount_list<br>console/tests/app_mnt_consistency_test.py::AppMntViewConsistencyTests::test_post_rejects_mount_without_volume_id<br>console/tests/app_mnt_consistency_test.py::AppMntViewConsistencyTests::test_post_rejects_malformed_mount_json |
| console.component.operation-aliases | 规范化组件操作别名 | active | regression | console.services.mcp_query_service._normalize_component_operation | console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_normalize_component_operation_aliases |
| console.component.pods | Component Pods | active | regression | console.services.mcp_query_service.call_tool[console.component.pods] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_component_pods_returns_normalized_runtime_instances |
| console.component.port-add-invalid-alias | Component Port Add Invalid Alias | active | regression | console.services.mcp_query_service.call_tool[console.component.port-add-invalid-alias] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_handle_component_ports_add_exposes_structured_alias_validation<br>console/tests/http_port_tcp_exposure_test.py::HTTPPortTCPExposureTests.test_add_invalid_alias_returns_400_before_port_lookup |
| console.component.port-batch-add | manage_component_ports 批量新增委托给批量服务 | active | regression | console.services.mcp_query_service.call_tool[console.component.port-batch-add] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_manage_component_ports_batch_add_delegates_to_batch_service |
| console.component.port-batch-enable-inner | manage_component_ports 批量开启内网端口只加载一次上下文 | active | regression | console.services.mcp_query_service.call_tool[console.component.port-batch-enable-inner] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_manage_component_ports_batch_enable_inner_loads_context_once |
| console.component.port-batch-enable-outer | manage_component_ports 批量开启外网端口接受整数项 | active | regression | console.services.mcp_query_service.call_tool[console.component.port-batch-enable-outer] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_manage_component_ports_batch_enable_outer_accepts_integer_items |
| console.component.port-batch-protocol | manage_component_ports 批量修改协议时归一化每一项 | active | regression | console.services.mcp_query_service.call_tool[rainbond_manage_component_ports#update_protocol] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_manage_component_ports_batch_update_protocol_passes_each_normalized_protocol |
| console.component.port-detail-not-found | 查询不存在的组件端口时返回 404 | active | regression | GET /console/teams/{tenantName}/apps/{serviceAlias}/ports/{port} | console/tests/http_port_tcp_exposure_test.py::HTTPPortTCPExposureTests.test_get_missing_port_returns_404_before_loading_variables |
| console.component.port-list | 查询组件端口列表 | active | regression | console.services.mcp_query_service.call_tool[rainbond_handle_component_ports#list] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_handle_component_ports_list_returns_ports |
| console.component.port-open-inner | 开放组件内网端口 | active | regression | console.services.mcp_query_service.call_tool[rainbond_manage_component_ports#enable_inner] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_manage_component_ports_enable_inner_maps_to_open_inner |
| console.component.port-open-outer-only | 仅开放组件公网端口 | active | regression | console.services.mcp_query_service.call_tool[rainbond_manage_component_ports#enable_outer_only] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_manage_component_ports_enable_outer_only_maps_to_only_open_outer |
| console.component.port-open-public | 打开组件公网端口 | active | regression | console.services.mcp_query_service.call_tool[rainbond_handle_component_ports] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_handle_component_ports_alias_action_maps_to_standard_action |
| console.component.port-operation-errors | 组件端口操作错误提示 | active | regression | console.services.app_config.port_service.AppPortService.manage_port | console/tests/port_service_delete_test.py::PortServiceDeleteTests::test_open_outer_protocol_mismatch_explains_how_to_resynchronize_inner_service<br>console/tests/port_service_delete_test.py::PortServiceDeleteTests::test_port_toggle_region_errors_use_action_specific_messages<br>console/tests/port_service_delete_test.py::PortServiceDeleteTests::test_port_toggle_region_errors_translate_common_recovery_cases<br>console/tests/port_service_delete_test.py::PortServiceDeleteTests::test_open_outer_http_default_route_failure_uses_user_facing_message<br>console/tests/port_service_delete_test.py::PortServiceDeleteTests::test_port_toggle_translates_unfriendly_service_errors<br>console/tests/port_service_delete_test.py::PortServiceDeleteTests::test_port_toggle_preserves_existing_actionable_service_errors |
| console.component.port-path-validation | 组件端口路径非法值返回客户端错误 | active | regression | console.views.app_config.app_port.AppPortManageView | console/tests/app_port_path_validation_test.py::AppPortPathValidationTests |
| console.component.port-protocol-normalize | 归一化组件端口协议参数 | active | regression | console.services.mcp_query_service.call_tool[rainbond_manage_component_ports#update_protocol] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_manage_component_ports_update_protocol_normalizes_protocol |
| console.component.port-protocol-validation | 调用服务前拦截非法组件端口协议 | active | regression | console.services.mcp_query_service.call_tool[rainbond_manage_component_ports#update_protocol] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_manage_component_ports_update_protocol_rejects_invalid_protocol_before_service_call |
| console.component.port-summary | 查看组件端口概览 | active | regression | console.services.mcp_query_service.call_tool[rainbond_manage_component_ports] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_manage_component_ports_summary_delegates_to_port_handler |
| console.component.port-toggle-events | 记录组件端口开关事件 | active | regression | console.services.app_config.port_service.AppPortService.manage_port | console/tests/port_service_delete_test.py::PortServiceDeleteTests::test_open_outer_port_synchronizes_region_component_event<br>console/tests/port_service_delete_test.py::PortServiceDeleteTests::test_close_outer_port_synchronizes_region_component_event<br>console/tests/port_service_delete_test.py::PortServiceDeleteTests::test_inner_port_toggle_keeps_region_component_event_path |
| console.component.probe-summary | 查看组件探针概览 | active | regression | console.services.mcp_query_service.call_tool[rainbond_manage_component_probe] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_manage_component_probe_summary_returns_probe_snapshot |
| console.component.recycle-schema-upgrade | Safely widen legacy recycle string columns | active | regression | console.management.commands.migrate_service_recycle_fields.migrate_service_recycle_fields | console/tests/recycle_schema_upgrade_test.py::RecycleSchemaUpgradeTests<br>console/tests/recycle_schema_upgrade_test.py::RecycleMySQLUpgradePlanTests |
| console.component.shared-config-mount-consistency | 保持共享配置文件挂载状态一致 | active | regression | console.views.app_config.app_mnt.AppMntView | console/tests/app_mnt_consistency_test.py::AppMntViewConsistencyTests::test_get_passes_mounted_pagination_to_service<br>console/tests/app_mnt_consistency_test.py::AppMntServiceConsistencyTests::test_batch_mount_stops_and_propagates_first_failure<br>console/tests/app_mnt_consistency_test.py::AppMntServiceConsistencyTests::test_batch_mount_rejects_missing_source_before_creating_any_relation<br>console/tests/app_mnt_consistency_test.py::AppMntServiceConsistencyTests::test_batch_mount_rolls_back_first_relation_when_second_mount_fails<br>console/tests/app_mnt_consistency_test.py::AppMntServiceConsistencyTests::test_batch_mount_logs_rollback_failure_and_preserves_original_error<br>console/tests/app_mnt_consistency_test.py::AppMntServiceConsistencyTests::test_batch_mount_logs_region_rollback_error_without_masking_mount_error<br>console/tests/app_mnt_consistency_test.py::AppMntServiceConsistencyTests::test_add_mount_compensates_region_when_console_persistence_fails<br>console/tests/app_mnt_consistency_test.py::AppMntServiceConsistencyTests::test_existing_config_mount_relation_remains_visible<br>console/tests/app_mnt_consistency_test.py::AppMntServiceConsistencyTests::test_existing_config_mount_relation_can_be_cancelled<br>console/tests/app_mnt_consistency_test.py::AppMntServiceConsistencyTests::test_cancel_mount_propagates_non_404_region_error<br>console/tests/app_mnt_consistency_test.py::AppMntServiceConsistencyTests::test_cancel_mount_cleans_console_relation_when_region_returns_404 |
| console.component.storage-create-mount | 创建组件共享存储挂载 | active | regression | console.services.mcp_query_service.call_tool[rainbond_manage_component_storage#create_mnt] | console/tests/mcp_query_storage_ops_test.py::ManageComponentStorageTests.test_create_mnt_batches_mounts |
| console.component.storage-create-volume | 创建组件存储卷 | active | regression | console.services.mcp_query_service.call_tool[rainbond_manage_component_storage#create_volume] | console/tests/mcp_query_storage_ops_test.py::ManageComponentStorageTests.test_create_volume_returns_created_and_volume<br>console/tests/mcp_query_storage_ops_test.py::ManageComponentStorageTests.test_create_volume_rejects_collision_with_existing_config_file_path |
| console.component.storage-custom-volume-filter | 过滤组件自定义卷列表中的内置卷类型 | active | regression | console.repositories.app_config.TenantServiceVolumnRepository.list_custom_volumes | console/tests/app_config_test.py::TenantServiceVolumnRepositoryTests.test_list_custom_volumes_treats_local_path_as_builtin_volume_type |
| console.component.storage-delete-missing-volume | Return not found when deleting a stale component volume | active | regression | DELETE /console/teams/{tenantName}/apps/{serviceAlias}/volumes/{volume_id} | console/tests/app_volume_view_test.py::AppVolumeManageViewTestCase::test_delete_returns_not_found_for_stale_volume |
| console.component.storage-delete-mount | 删除组件共享存储挂载 | active | regression | console.services.mcp_query_service.call_tool[rainbond_manage_component_storage#delete_mnt] | console/tests/mcp_query_storage_ops_test.py::ManageComponentStorageTests.test_delete_mnt_removes_relation |
| console.component.storage-delete-volume | 删除组件存储卷 | active | regression | console.services.mcp_query_service.call_tool[rainbond_manage_component_storage#delete_volume] | console/tests/mcp_query_storage_ops_test.py::ManageComponentStorageTests.test_delete_volume_requires_force_branch<br>console/tests/mcp_query_storage_ops_test.py::ManageComponentStorageTests.test_delete_volume_success_branch |
| console.component.storage-summary | 查看组件存储概览 | active | regression | console.services.mcp_query_service.call_tool[rainbond_manage_component_storage] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_manage_component_storage_summary_returns_storage_snapshot<br>console/tests/mcp_query_storage_ops_test.py::ManageComponentStorageTests.test_summary_includes_config_file_volumes |
| console.component.storage-target-scope | 拒绝操作其他组件的存储卷 | active | regression | console.services.mcp_query_service.call_tool[rainbond_manage_component_storage#update_volume] | console/tests/mcp_query_storage_ops_test.py::ManageComponentStorageTests.test_update_volume_rejects_volume_id_from_another_component |
| console.component.storage-update-capacity | Component Storage Update Capacity | active | regression | console.views.app_config.app_volume.AppVolumeManageView.put | console/tests/app_volume_view_test.py::AppVolumeManageViewTestCase.test_put_allows_updating_volume_capacity_without_path_change |
| console.component.storage-update-volume | 按当前路径更新组件存储卷 | active | regression | console.services.mcp_query_service.call_tool[rainbond_manage_component_storage#update_volume] | console/tests/mcp_query_storage_ops_test.py::ManageComponentStorageTests.test_update_volume_can_resolve_target_by_current_volume_path |
| console.component.storage-update-volume-capacity | Component Storage Update Volume Capacity | active | regression | console.services.mcp_query_service.call_tool[rainbond_manage_component_storage] | console/tests/mcp_query_storage_ops_test.py::ManageComponentStorageTests.test_update_volume_allows_capacity_change_without_path_change |
| console.component.summary | 查看组件概览 | active | regression | console.services.mcp_query_service.call_tool[rainbond_get_component_summary] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_component_summary_returns_aggregated_info |
| console.component.tcp-port-close-release | 数据中心路由释放后清理 TCP 端口映射 | active | regression | console.services.app_config.port_service.AppPortService.manage_port | console/tests/port_service_delete_test.py::PortServiceDeleteTests::test_close_tcp_port_releases_all_region_routes_before_local_mapping<br>console/tests/port_service_delete_test.py::PortServiceDeleteTests::test_close_tcp_port_with_no_region_routes_deletes_stale_local_mapping<br>console/tests/port_service_delete_test.py::PortServiceDeleteTests::test_close_tcp_port_preserves_local_mapping_when_region_query_fails<br>console/tests/port_service_delete_test.py::PortServiceDeleteTests::test_close_tcp_port_preserves_local_mapping_when_region_delete_fails |
| console.component.upgrade-returns-task-id | 返回已受理的组件更新任务标识 | active | regression | console.views.app_manage.UpgradeAppView.post | console/tests/component_upgrade_event_view_test.py::ComponentUpgradeEventViewTests |
| console.component.volume-delete-blocks-shared-mount | 被共享挂载时阻止删除组件存储卷 | active | regression | console.services.app_config.volume_service.AppVolumeService.delete_service_volume_by_id | console/tests/app_config_volume_delete_test.py::AppVolumeDeleteTests.test_delete_service_volume_rejects_shared_mount_even_when_forced |
| console.component.volume-delete-safe-retry | 清理确认前保留卷重试记录 | active | regression | console.services.app_config.volume_service.AppVolumeService.delete_service_volume_by_id | console/tests/app_config_volume_delete_test.py::AppVolumeDeleteSafetyTests |
| console.component.volume-expansion-reconciles-drift | Forward stored capacity to reconcile PVC drift | active | regression | console.views.app_config.app_volume.AppVolumeManageView.put | console/tests/app_volume_view_test.py::AppVolumeManageViewTestCase::test_put_forwards_same_capacity_for_pvc_reconciliation |
| console.component.volume-expansion-runtime | Propagate PVC volume expansion runtime fields | active | unit | console.services.app_config.volume_service.AppVolumeService.get_service_volumes | console/tests/app_volume_service_expansion_test.py::AppVolumeServiceExpansionTestCase::test_attach_volume_runtime_status_merges_expansion_fields |
| console.component.volume-expansion-update | Validate and forward component volume expansion | active | regression | console.views.app_config.app_volume.AppVolumeManageView.put | console/tests/app_volume_view_test.py::AppVolumeManageViewTestCase::test_put_rejects_volume_capacity_shrink |
| console.component.volume-name-input-validation | 组件存储名称类型校验 | active | regression | console.views.app_config.app_volume.AppVolumeView.post | console/tests/app_volume_name_validation_test.py::AppVolumeNameValidationTests |
| console.component.volume-update-rejects-foreign-owner | 副作用前拒绝外部组件卷更新 | active | regression | console.views.app_config.app_volume.AppVolumeManageView.put | console/tests/app_volume_view_test.py::AppVolumeManageViewTestCase.test_put_rejects_volume_owned_by_another_component_before_side_effects |
| console.config.expected-conflict | 配置已存在时返回预期冲突并停止上报 | active | regression | console.views.base.custom_exception_handler | console/tests/regionapibaseclient_test.py::RegionApiBaseHttpClientTestCase.test_config_exist_error_returns_conflict_response<br>console/tests/sentry_config_test.py::test_before_send_drops_expected_config_conflict |
| console.database.repair-missing-applied-required-tables | 按已应用迁移状态补齐缺失的关键业务表 | active | regression | repair_legacy_schema.repair_missing_required_tables | console/tests/applied_schema_repair_test.py::AppliedSchemaRepairTests |
| console.database.required-schema-startup-gate | 启动前核验关键模型注册与表列完整性 | active | regression | entrypoint migrate then verify_required_schema | console/tests/entrypoint_test.py::EntrypointGunicornTest.test_database_startup_plans_repairs_before_applying_and_migrating<br>console/tests/schema_verification_test.py::RequiredSchemaVerificationTestCase |
| console.database.transient-unavailable | 统一瞬时数据库不可用响应 | active | regression | console.utils.database_errors.is_transient_database_error | console/tests/regionapibaseclient_test.py::RegionApiBaseHttpClientTestCase.test_transient_database_error_returns_retryable_503<br>console/tests/sentry_config_test.py::test_before_send_groups_transient_database_outages_with_stable_fingerprint |
| console.delivery.legacy-market-upgrade | 旧市场安装兼容新交付版本升级 | active | regression | console.services.delivery_upgrade_source.DeliveryUpgradeSource | console/tests/delivery_legacy_upgrade_test.py::DeliveryLegacyUpgradeTest |
| console.dependency.concurrent-duplicate | 处理并发重复组件依赖 | active | regression | console.services.app_config.app_relation_service.AppServiceRelationService.add_service_dependency | console/tests/app_relation_service_test.py::AppRelationServiceTests.test_add_service_dependency_converts_insert_race_to_existing_relation |
| console.dependency.invalid-container-port | Dependency Invalid Container Port | active | regression | console.services.app_config.app_relation_service.AppServiceRelationService | console/tests/app_relation_service_test.py::AppRelationServiceTests.test_add_service_dependency_rejects_unknown_dep_service_port |
| console.deploy-diagnostics.offline-mode | 离线模式禁用部署诊断上报 | active | regression | console.services.enterprise_first_deploy_service.EnterpriseFirstDeployService | console/tests/enterprise_first_deploy_service_test.py::EnterpriseFirstDeployServiceTests.test_offline_mode_does_not_start_report_sweeper<br>console/tests/enterprise_first_deploy_service_test.py::EnterpriseFirstDeployServiceTests.test_online_mode_starts_report_sweeper<br>console/tests/enterprise_first_deploy_service_test.py::EnterpriseFirstDeployServiceTests.test_offline_mode_skips_report_request<br>console/tests/enterprise_first_deploy_service_test.py::EnterpriseFirstDeployServiceTests.test_offline_mode_does_not_create_deploy_tracking<br>console/tests/enterprise_first_deploy_service_test.py::EnterpriseFirstDeployServiceTests.test_offline_mode_does_not_persist_source_check_failure<br>console/tests/enterprise_first_deploy_service_test.py::EnterpriseFirstDeployServiceTests.test_offline_mode_marks_first_deploy_report_handled_without_thread<br>console/tests/enterprise_first_deploy_service_test.py::EnterpriseFirstDeployServiceTests.test_offline_mode_removes_unreported_deploy_attempt<br>console/tests/enterprise_first_deploy_service_test.py::EnterpriseFirstDeployServiceTests.test_offline_mode_forgets_unpersisted_report |
| console.deploy-diagnostics.source-check | 源码构建源检测失败诊断埋点 | active | regression | console.views.app_create.app_check.AppCheck.get | console/tests/app_check_view_test.py::AppCheckSourceDiagnosticTests.test_get_reports_source_check_failure_without_changing_response<br>console/tests/source_component_service_test.py::SourceComponentServiceTests.test_auto_create_component_raises_on_check_failure<br>console/tests/enterprise_first_deploy_service_test.py::EnterpriseFirstDeployServiceTests.test_report_source_check_failure_sends_pre_deploy_diagnostic |
| console.deploy-diagnostics.v3 | 部署失败 v3 诊断埋点 | active | regression | console.services.enterprise_first_deploy_service.EnterpriseFirstDeployService | console/tests/enterprise_first_deploy_service_test.py<br>console/tests/app_build_first_deploy_test.py::AppBuildFirstDeployTrackingTests.test_app_build_tracks_source_image_and_package_deploy_types<br>console/tests/market_app_first_deploy_test.py::MarketAppFirstDeployTrackingTests.test_install_app_reports_first_deploy_tracking_for_market_install<br>console/tests/compose_check_first_deploy_test.py<br>console/tests/compose_build_first_deploy_test.py::ComposeBuildFirstDeployTrackingTests.test_compose_build_tracks_first_deploy_and_binds_all_component_events<br>console/tests/auto_create_first_deploy_tracking_test.py<br>console/tests/platform_plugin_first_deploy_test.py::PlatformPluginFirstDeployTrackingTests.test_install_platform_plugin_reports_first_deploy_tracking |
| console.endpoint-address.reject-invalid-format | 拒绝既不是 IP 也不是域名的非法端点地址 | active | regression | console.utils.validation.validate_endpoint_address | console/tests/utils/validation_test.py::EndpointValidationTests.test_validate_endpoint_address_rejects_invalid_format |
| console.endpoint-address.reject-special-ranges | 拒绝 unspecified 和 loopback 的端点地址 | active | regression | console.utils.validation.validate_endpoint_address | console/tests/utils/validation_test.py::EndpointValidationTests.test_validate_endpoint_address_rejects_special_ranges |
| console.endpoint-list.normalize-scheme-port | 在多端点校验前规范化协议和端口 | active | regression | console.utils.validation.validate_endpoints_info | console/tests/utils/validation_test.py::EndpointValidationTests.test_validate_endpoints_info_normalizes_scheme_and_port |
| console.endpoint-list.reject-duplicate | 在多实例端点列表中拒绝重复地址 | active | regression | console.utils.validation.validate_endpoints_info | console/tests/utils/validation_test.py::EndpointValidationTests.test_validate_endpoints_info_rejects_duplicate_addresses |
| console.enterprise-config.concurrent-initialization | 处理企业配置并发初始化 | active | regression | console.services.config_service.ConfigService.add_config | console/tests/config_service_test.py::EnterpriseConfigServiceTests.test_add_config_returns_existing_record_when_concurrent_create_wins<br>console/tests/config_service_test.py::EnterpriseConfigServiceTests.test_initialization_uses_config_created_after_bulk_lookup |
| console.enterprise-config.custom-fields-disabled-bool | get_custom_fields 包含被禁用的布尔字段 | active | regression | console.services.config_service.EnterpriseConfigService.get_custom_fields | console/tests/config_service_test.py::EnterpriseConfigServiceTests.test_get_custom_fields_includes_disabled_bool_fields |
| console.enterprise-config.user-context | 解析企业配置服务用户上下文 | active | regression | console.services.config_service.EnterpriseConfigService.__init__ | console/tests/config_service_test.py::EnterpriseConfigServiceTests.test_enterprise_config_service_defaults_user_id_to_none<br>console/tests/config_service_test.py::EnterpriseConfigServiceTests.test_enterprise_config_service_keeps_explicit_user_id |
| console.enterprise-init.empty-region | 集群初始化前返回空默认区域 | active | regression | console.views.team.InitDefaultInfoView.post | console/tests/team_init_default_view_test.py::InitDefaultInfoViewTestCase.test_post_returns_null_default_region_when_enterprise_has_no_regions |
| console.enterprise-teams.region-resource-quotas | Isolate team quotas and usage by cluster | active | regression | console.services.team_services.TeamService.jg_teams | console/tests/enterprise_teams_query_scope_test.py::EnterpriseTeamsQueryScopeTest.test_jg_teams_uses_region_config_order_and_skips_orphan_relations |
| console.enterprise-teams.unavailable-region-response | 集群资源无响应时保留团队列表 | active | regression | console.services.team_services.TeamService.get_region_tenant | console/tests/enterprise_teams_query_scope_test.py::EnterpriseTeamsQueryScopeTest.test_missing_region_response_does_not_break_the_team_list |
| console.enterprise.bind-market-token-decode | 解码云市绑定企业的认证信息 | active | regression | console.views.enterprise_active.BindMarketEnterpriseOptimizAccessTokenView.post | console/tests/bind_market_token_decode_test.py::BindMarketTokenDecodeTest.test_market_info_is_base64_decoded |
| console.enterprise.component-health-upgrade-compatibility | Platform component replica health and completion across region upgrades | active | regression | console.services.enterprise_services.EnterpriseServices.get_rbdcomponents | console/tests/enterprise_component_health_test.py::EnterpriseComponentHealthTest |
| console.enterprise.region-component-list | 查看集群控制面组件列表 | active | regression | console.services.mcp_query_service.call_tool[rainbond_query_region_rbd_components] | console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_query_region_rbd_components_returns_components_for_enterprise_admin |
| console.enterprise.region-create | 创建企业集群 | active | regression | console.services.mcp_query_service.call_tool[rainbond_create_region] | console/tests/mcp_query_service_test.py::MCPQueryServiceRegionMutationTests.test_create_region_executes_directly |
| console.enterprise.region-dashboard-not-found | 集群仪表盘目标缺失时返回 404 | active | regression | console.views.enterprise.EnterpriseRegionDashboard.dispatch | console/tests/enterprise_region_dashboard_notfound_test.py::EnterpriseRegionDashboardNotFoundTest.test_missing_region_returns_clean_404 |
| console.enterprise.region-delete | 删除企业集群 | active | regression | console.services.mcp_query_service.call_tool[rainbond_delete_region] | console/tests/mcp_query_service_test.py::MCPQueryServiceRegionMutationTests.test_delete_region_executes_directly |
| console.enterprise.region-detail | 查看企业集群详情 | active | regression | console.services.mcp_query_service.call_tool[rainbond_get_region_detail] | console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_get_region_detail_returns_region_data |
| console.enterprise.region-detail-by-name | 按集群名称查看企业集群详情 | active | regression | console.services.mcp_query_service.call_tool[rainbond_get_region_detail] | console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_get_region_detail_accepts_region_name |
| console.enterprise.region-detail-no-cross-fallback | 不同集群 ID 无效时不跨字段回退 | active | regression | console.services.mcp_query_service.call_tool[rainbond_get_region_detail] | console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_get_region_detail_does_not_override_distinct_bad_region_id |
| console.enterprise.region-detail-region-name-fallback | 集群详情支持从集群 ID 回退到名称查询 | active | regression | console.services.mcp_query_service.call_tool[rainbond_get_region_detail] | console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_get_region_detail_treats_missing_region_id_as_region_name |
| console.enterprise.region-detail-schema | 集群详情工具 schema 暴露集群名称参数 | active | regression | console.services.mcp_query_service._tool_get_region_detail | console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_get_region_detail_schema_accepts_region_name |
| console.enterprise.region-list | 查看企业集群列表 | active | regression | console.services.mcp_query_service.call_tool[rainbond_query_regions] | console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_query_regions_requires_enterprise_admin<br>console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_query_regions_returns_paginated_regions_for_enterprise_admin<br>console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_query_regions_rejects_cross_enterprise_access_for_enterprise_admin |
| console.enterprise.region-list-authz | 校验企业集群列表访问权限 | active | regression | console.services.mcp_query_service.query_regions | console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_query_regions_requires_enterprise_admin<br>console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_query_regions_rejects_cross_enterprise_access_for_enterprise_admin |
| console.enterprise.region-node-detail | 查看集群节点详情 | active | regression | console.services.mcp_query_service.call_tool[rainbond_get_region_node_detail] | console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_get_region_node_detail_returns_node_detail_for_enterprise_admin |
| console.enterprise.region-node-list | 查看集群节点列表 | active | regression | console.services.mcp_query_service.call_tool[rainbond_query_region_nodes] | console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_query_region_nodes_returns_nodes_for_enterprise_admin |
| console.enterprise.region-update | 更新企业集群 | active | regression | console.services.mcp_query_service.call_tool[rainbond_update_region] | console/tests/mcp_query_service_test.py::MCPQueryServiceRegionMutationTests.test_update_region_executes_directly_with_merged_full_payload |
| console.enterprise.resource-category-ordering | 企业资源分类缺失时保留正常响应 | active | regression | console.views.enterprise.EnterpriseNamespaceResource.get / EnterpriseConvertResource.get | console/tests/enterprise_resource_categories_test.py::EnterpriseNamespaceResourceCategoriesTests<br>console/tests/enterprise_resource_categories_test.py::EnterpriseConvertResourceCategoriesTests |
| console.events.batch-dependencies | 批量解析组件事件依赖名称 | active | regression | console.services.event_dependencies.populate_event_dependencies | console/tests/event_dependencies_test.py::EventDependenciesTests |
| console.external-http.unavailable-response | 统一外部 HTTP 连接故障响应 | active | regression | console.utils.external_http_errors.is_retryable_external_http_error | console/tests/regionapibaseclient_test.py::RegionApiBaseHttpClientTestCase.test_external_http_failure_returns_retryable_502<br>console/tests/sentry_config_test.py::test_before_send_groups_external_http_failures_by_host_and_path |
| console.file-manage.region-request-timeout | 文件管理区域请求使用选定容器与更长超时 | active | regression | www.apiclient.regionapi.RegionInvokeApi.get_files | console/tests/file_manage_service_test.py::test_region_api_get_files_uses_container_name_and_longer_timeout |
| console.file-manage.selected-container-forwarding | 列出文件管理内容时透传用户选择的容器名 | active | regression | console.services.group_service.GroupService.get_file_and_dir | console/tests/file_manage_service_test.py::test_get_file_and_dir_forwards_selected_container_name |
| console.file-manager.scoped-batch-operations | Proxy batch file operations within authenticated component scope | active | regression | console.views.file_operate.FileOperateProxyView | console/tests/file_operate_access_test.py::FileOperateAccessTests.test_batch_operations_use_authenticated_component_proxy_and_routes<br>console/tests/file_operate_access_test.py::FileOperateAccessTests.test_metadata_only_file_context_does_not_list_the_container<br>console/tests/file_operate_access_test.py::FileOperateAccessTests.test_automatic_file_upstream_uses_configured_region_host |
| console.file-operate.authenticated-component-proxy | Authenticate and authorize component file management | active | regression | FileOperateProxyView | console/tests/file_operate_access_test.py::FileOperateAccessTests |
| console.file-operate.generic-proxy-denial | Prevent anonymous generic proxy access to container files | active | regression | RegionRealtimeProxyView.dispatch | console/tests/file_operate_access_test.py::FileOperateAccessTests |
| console.file-operate.mutual-tls-upstream | 文件操作支持已配置 HTTPS Region API 的双向证书认证 | active | regression | console.utils.realtime_proxy.proxy_http_request | console/tests/file_operate_mtls_test.py::FileOperateMTLSTests |
| console.file-operate.raw-authorized-transfer | Preserve raw multipart and streaming transfers with trusted component credentials | active | regression | proxy_http_request(file_scope) | console/tests/file_operate_access_test.py::FileOperateAccessTests |
| console.file-operate.scoped-file-url | Return a component file proxy address compatible with the existing UI | active | regression | ManageFile.get | console/tests/file_operate_access_test.py::FileOperateAccessTests |
| console.file-transfer.native-download | Authenticated native download preserves range responses | active | regression | console.views.file_operate.FileOperateProxyView | console/tests/file_operate_access_test.py::FileOperateAccessTests.test_native_download_uses_login_cookie_and_preserves_range_headers |
| console.file-transfer.scoped-proxy | Transfer operations retain component scope and permissions | active | regression | console.views.file_operate.FileOperateProxyView | console/tests/file_operate_access_test.py::FileOperateAccessTests.test_transfer_operations_are_allowlisted_and_component_scoped |
| console.first-deploy.concurrent-record-cleanup | 兼容首次部署追踪记录并发清理 | active | regression | console.repositories.first_deploy_repo.EnterpriseFirstDeployRepository.update_payload | console/tests/first_deploy_repo_test.py::EnterpriseFirstDeployRepositoryConcurrencyTests |
| console.first-deploy.vm-create-tracking | VM create tracking preserves the real database transaction | active | regression | console.views.app_create.vm_run.VMRunCreateView.post | console/tests/deploy_diagnostics_extended_entrypoints_test.py::ExtendedDeployDiagnosticsEntrypointTests.test_vm_create_tracks_and_marks_success_without_deploy_event |
| console.gateway.certificate-delete-idempotent | Delete missing gateway certificate idempotently | active | regression | DELETE /console/teams/{tenant}/certificates/{certificate_id} | console/tests/app_domain_certificate_test.py::TenantCertificateDeleteTests::test_delete_missing_certificate_is_idempotent |
| console.gateway.client-ca-management | Manage gateway client CA certificates | active | regression | console.services.app_config.domain_service.DomainService.add_certificate | console/tests/app_domain_certificate_test.py::GatewayClientCAManagementTests<br>console/tests/utils/certutil_test.py::CertUtilTests.test_validate_ca_certificate |
| console.gateway.component-env-upsert-schema | Gateway Component Env Upsert Schema | active | regression | console.services.mcp_query_service.call_tool[console.gateway.component-env-upsert-schema] | console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_manage_component_envs_schema_exposes_single_item_upsert_guidance |
| console.gateway.create-app-invalid-display-name | create_app 对非法应用名返回结构化错误详情 | active | regression | console.services.mcp_query_service.call_tool[console.gateway.create-app-invalid-display-name] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_app_returns_structured_details_for_illegal_app_name |
| console.gateway.create-app-k8s-name-schema | Gateway Create App K8s Name Schema | active | regression | console.services.mcp_query_service.call_tool[console.gateway.create-app-k8s-name-schema] | console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_create_app_tool_schema_exposes_k8s_app_constraints |
| console.gateway.create-http-rule | 创建 HTTP 网关规则 | active | regression | console.services.mcp_query_service.call_tool[rainbond_create_gateway_rules] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_gateway_rules_http_returns_bound_rule |
| console.gateway.create-tcp-rule | 创建 TCP 网关规则 | active | regression | console.services.mcp_query_service.call_tool[rainbond_create_gateway_rules] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_gateway_rules_tcp_returns_bound_rule |
| console.gateway.dependency-container-port-schema | Gateway Dependency Container Port Schema | active | regression | console.services.mcp_query_service.call_tool[console.gateway.dependency-container-port-schema] | console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_manage_component_dependency_schema_exposes_container_port_guidance |
| console.gateway.domain-mtls-proxy | Proxy gateway domain mTLS updates | active | regression | www.apiclient.regionapi.RegionInvokeApi.api_gateway_delete_proxy | console/tests/app_domain_certificate_test.py::GatewayMTLSProxyTests |
| console.gateway.domain-port-required | 组件端口不存在时拒绝绑定域名 | active | regression | console.views.app_config.app_domain.ServiceDomainView.post | console/tests/service_domain_view_test.py::ServiceDomainViewTests.test_post_rejects_missing_component_port_before_binding_domain |
| console.gateway.domain-query-port-validation | Validate domain query component ports | active | regression | console.views.app_config.app_domain.ServiceDomainView.get | console/tests/service_domain_port_validation_test.py::ServiceDomainPortValidationTests |
| console.gateway.http-port-not-open | 对外端口未开启时拦截 HTTP 网关创建 | active | regression | console.services.mcp_query_service.create_gateway_rules[http] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_gateway_rules_http_rejects_when_outer_port_is_unavailable |
| console.gateway.http-port-open-failure | HTTP 网关开端口失败时拦截创建 | active | regression | console.services.mcp_query_service.create_gateway_rules[http] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_gateway_rules_http_rejects_port_open_failure |
| console.gateway.http-required | 创建 HTTP 网关规则时必须提供 http 参数 | active | regression | console.services.mcp_query_service.create_gateway_rules[http] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_gateway_rules_requires_http_payload |
| console.gateway.http-rule-guard | 拦截重复的 HTTP 网关规则 | active | regression | console.services.mcp_query_service.create_gateway_rules[http] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_gateway_rules_http_rejects_duplicate_rule |
| console.gateway.http-third-party-guard | 第三方组件不支持 HTTP 网关策略时拦截创建 | active | regression | console.services.mcp_query_service.create_gateway_rules[http] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_gateway_rules_http_rejects_invalid_third_party_component |
| console.gateway.operation-schema | 暴露组件端口管理操作枚举 | active | regression | console.services.mcp_query_service._tool_manage_component_ports | console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_manage_component_ports_tool_schema_exposes_operation_enum |
| console.gateway.port-action-schema | 暴露组件端口操作枚举 | active | regression | console.services.mcp_query_service._tool_handle_component_ports | console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_handle_component_ports_tool_schema_exposes_action_enum |
| console.gateway.port-constraints-schema | Gateway Port Constraints Schema | active | regression | console.services.mcp_query_service.call_tool[console.gateway.port-constraints-schema] | console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_manage_component_ports_tool_schema_exposes_port_constraints |
| console.gateway.port-protocol-schema | 暴露组件端口协议枚举 | active | regression | console.services.mcp_query_service._tool_manage_component_ports | console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_manage_component_ports_tool_schema_exposes_protocol_enum |
| console.gateway.protocol-guard | 拦截不支持的网关协议 | active | regression | console.services.mcp_query_service.create_gateway_rules | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_gateway_rules_rejects_invalid_protocol |
| console.gateway.rule-input-validation | 校验网关规则输入 | active | regression | console.services.mcp_query_service.call_tool[rainbond_create_gateway_rules] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_gateway_rules_http_returns_bound_rule<br>console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_gateway_rules_http_validates_nested_required_fields<br>console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_gateway_rules_http_rejects_unknown_component_port<br>console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_gateway_rules_tcp_validates_nested_required_fields<br>console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_gateway_rules_tcp_rejects_invalid_endpoint<br>console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_gateway_rules_tcp_rejects_unknown_component_port<br>console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_gateway_rules_schema_describes_nested_requirements |
| console.gateway.source-code-from-schema | Gateway Source Code From Schema | active | regression | console.services.mcp_query_service.call_tool[console.gateway.source-code-from-schema] | console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_create_component_from_source_schema_exposes_code_from_guidance |
| console.gateway.tcp-endpoint-validation | TCP访问地址校验及规则归属保护 | active | regression | console.services.app_config.domain_service.DomainService.bind_tcpdomain / update_tcpdomain | console/tests/tcp_endpoint_validation_test.py::TCPEndpointValidationTests |
| console.gateway.tcp-port-open-failure | TCP 网关开端口失败时拦截创建 | active | regression | console.services.mcp_query_service.create_gateway_rules[tcp] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_gateway_rules_tcp_rejects_port_open_failure |
| console.gateway.tcp-required | 创建 TCP 网关规则时必须提供 tcp 参数 | active | regression | console.services.mcp_query_service.create_gateway_rules[tcp] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_gateway_rules_requires_tcp_payload |
| console.gateway.tcp-third-party-guard | 第三方组件不支持 TCP 网关策略时拦截创建 | active | regression | console.services.mcp_query_service.create_gateway_rules[tcp] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_gateway_rules_tcp_rejects_invalid_third_party_component |
| console.gateway.tcp-traffic-policy | Authorize TCP traffic policy changes and preserve component detail fields | active | regression | POST /console/v2/proxy-pass/gateway/{tenant}/routes/tcp/{name}/traffic-policy | console/tests/tcp_traffic_policy_test.py::TCPTrafficPolicyTests<br>console/tests/http_port_tcp_exposure_test.py::HTTPPortTCPExposureTests.test_port_details_preserve_traffic_policy_and_ready_nodes |
| console.gray-release.route-update-errors-propagate | Gray release propagates route update errors | active | regression | console.services.gray_release_service.GrayReleaseService._update_apisix_route_weights | console/tests/gray_release_service_test.py::GrayReleaseRouteUpdateTests.test_update_apisix_route_weights_propagates_region_errors |
| console.gray-release.update-route-query-params | Gray Release Update Route Query Params | active | regression | console.services.gray_release_service.GrayReleaseService.update_route | console/tests/gray_release_service_test.py::GrayReleaseRouteUpdateTests.test_update_apisix_route_weights_keeps_service_alias_and_port_in_query |
| console.gray-release.update-route-query-uses-original-port | Gray Release Update Route Query Uses Original Port | active | regression | console.services.gray_release_service.GrayReleaseService.update_route | console/tests/gray_release_service_light_test.py::GrayReleaseRouteUpdateLightTests.test_update_route_query_uses_original_service_port_when_ports_differ |
| console.groupcopy.package-build-guard | 上传软件包组件禁止快速复制 | active | regression | console.services.groupcopy_service.GroupAppCopyService.get_modify_group_metadata | console/tests/groupcopy_service_test.py::GroupAppCopyServiceTests.test_get_modify_group_metadata_rejects_package_build |
| console.helm-release.delete | 删除 Helm 发布并清理来源记录 | active | regression | console.views.team_resources.HelmReleaseDetailView.delete | console/tests/team_resources_test.py::HelmReleasesViewTestCase |
| console.helm-release.detail | 查看 Helm 发布详情 | active | regression | console.views.team_resources.HelmReleaseDetailView.get | console/tests/team_resources_test.py::HelmReleasesViewTestCase.test_get_enriches_helm_release_detail_with_source_info |
| console.helm-release.history | 查看 Helm 发布历史 | active | regression | console.views.team_resources.HelmReleaseHistoryView.get | console/tests/team_resources_test.py::HelmReleasesViewTestCase.test_get_uses_team_namespace_for_helm_release_history |
| console.helm-release.install | 安装 Helm 发布并保存来源记录 | active | regression | console.views.team_resources.HelmReleasesView.post | console/tests/team_resources_test.py::HelmReleasesViewTestCase.test_post_persists_install_source_after_success |
| console.helm-release.list | 查看 Helm 发布列表 | active | regression | console.views.team_resources.HelmReleasesView.get | console/tests/team_resources_test.py::HelmReleasesViewTestCase.test_get_enriches_helm_release_list_with_source_info |
| console.helm-release.resolve-store-source | 操作前解析 Helm 商店来源信息 | active | regression | console.views.team_resources.Resolve store-backed helm source metadata | console/tests/team_resources_test.py::HelmReleasesViewTestCase.test_post_enriches_store_install_with_saved_repo_metadata |
| console.helm-release.rollback | 回滚 Helm 发布 | active | regression | console.views.team_resources.HelmReleaseRollbackView.post | console/tests/team_resources_test.py::HelmReleasesViewTestCase.test_post_uses_team_namespace_for_helm_release_rollback |
| console.helm-release.source-tracking | 追踪 Helm 发布来源信息 | active | regression | console.views.team_resources.Helm release source persistence lifecycle | console/tests/team_resources_test.py::HelmReleasesViewTestCase.test_post_persists_install_source_after_success<br>console/tests/team_resources_test.py::HelmReleasesViewTestCase.test_put_persists_upgrade_source_after_success<br>console/tests/team_resources_test.py::HelmReleasesViewTestCase.test_delete_cleans_up_saved_install_source_after_success |
| console.helm-release.team-namespace-ops | 在团队命名空间内执行 Helm 操作 | active | regression | console.views.team_resources.Helm release lifecycle uses tenant namespace | console/tests/team_resources_test.py::HelmReleasesViewTestCase.test_post_uses_team_namespace_for_helm_install<br>console/tests/team_resources_test.py::HelmReleasesViewTestCase.test_delete_uses_team_namespace_for_helm_release_uninstall<br>console/tests/team_resources_test.py::HelmReleasesViewTestCase.test_put_uses_team_namespace_for_helm_release_upgrade<br>console/tests/team_resources_test.py::HelmReleasesViewTestCase.test_post_uses_team_namespace_for_helm_release_rollback |
| console.helm-release.upgrade | 升级 Helm 发布并保存来源记录 | active | regression | console.views.team_resources.HelmReleaseDetailView.put | console/tests/team_resources_test.py::HelmReleasesViewTestCase.test_put_persists_upgrade_source_after_success |
| console.helm-repo.input-length | 持久化前校验 Helm 仓库字段 | active | regression | console.views.helm_app.HelmRepo | console/tests/helm_repo_view_test.py::HelmRepoViewTests.test_post_rejects_repo_url_longer_than_model_limit<br>console/tests/helm_repo_view_test.py::HelmRepoViewTests.test_put_rejects_repo_url_longer_than_model_limit<br>console/tests/helm_repo_view_test.py::HelmRepoViewTests.test_post_accepts_repo_url_at_model_limit<br>console/tests/helm_repo_view_test.py::HelmRepoViewTests.test_post_rejects_missing_or_overlong_repo_identity |
| console.helm.build | 构建 Helm 应用模板 | active | regression | console.services.mcp_query_service.call_tool[rainbond_build_helm_app] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_build_helm_app_generates_template |
| console.helm.check | 检查 Helm 应用 | active | regression | console.services.mcp_query_service.call_tool[rainbond_check_helm_app] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_check_helm_app_returns_check_result |
| console.helm.daemonset-template | Helm DaemonSet 资源映射为组件模板 | active | regression | console.services.helm_app_yaml.HelmAppService.generate_template | console/tests/app_manage_test.py::ComponentDaemonSetSupportTests.test_helm_template_maps_daemonset_resource_type |
| console.image-webhook.harbor-push-artifact | 解析 Harbor 镜像推送 Webhook | active | regression | console.views.webhook.parse_image_webhook_payload | console/tests/webhook_test.py::ImageWebhookPayloadTestCase |
| console.image.python36-websocket-client | Console 镜像 Python 3.6 websocket-client 兼容性 | active | regression | requirements.txt | console/tests/dependency_compat_test.py::ConsoleImageDependencyCompatibilityTests |
| console.image.runner-detect | 根据仓库前缀识别 runner 镜像 | active | regression | console.utils.runner_util.is_runner | console/tests/utils/image_classify_test.py::ImageClassifyTests.test_is_runner |
| console.image.slug-detect | 为非 docker 类语言识别基于 runner 的 slug 镜像 | active | regression | console.utils.slug_util.is_slug | console/tests/utils/image_classify_test.py::ImageClassifyTests.test_is_slug |
| console.init-cluster.prefer-latest-pending | 初始化时优先选择最新待处理集群 | active | regression | console.repositories.init_cluster.Cluster.get_rke_cluster_exclude_integrated | console/tests/init_cluster_test.py::ClusterRepositoryTests.test_get_rke_cluster_exclude_integrated_prefers_latest_pending_cluster |
| console.init-cluster.recycle-empty-interconnected | 回收空白联通集群用于重新初始化 | active | regression | console.repositories.init_cluster.Cluster.get_rke_cluster_exclude_integrated | console/tests/init_cluster_test.py::ClusterRepositoryTests.test_get_rke_cluster_exclude_integrated_recycles_blank_cluster |
| console.k8s-attribute.cmd-args-yaml | 将 cmd 和 args Kubernetes 属性规范化为 YAML 数组 | active | regression | console.services.k8s_attribute.ComponentK8sAttributeService.create_k8s_attribute | console/tests/k8s_attribute_service_test.py::ComponentK8sAttributeServiceTests |
| console.k8s-attribute.create-payload-validation | K8s属性创建输入校验 | active | regression | console.services.k8s_attribute.ComponentK8sAttributeService.create_k8s_attribute | console/tests/k8s_attribute_input_validation_test.py::K8sAttributeInputValidationTests |
| console.k8s-attribute.upsert-region-sync | Console 与 region 组件 K8s 属性幂等同步 | active | regression | console.services.k8s_attribute.ComponentK8sAttributeService | console/tests/k8s_attribute_service_test.py |
| console.k8s-namespace.normalize-user-prefix | 将用户名规范化为合法的 Kubernetes 命名空间名 | active | regression | console.utils.validation.normalize_name_for_k8s_namespace | console/tests/utils/validation_test.py::NamespaceNormalizationTests.test_normalize_name_for_k8s_namespace |
| console.k8s-resource.crd-cascade-delete | CRD cascade deletion synchronizes Console metadata | active | regression | console.services.k8s_resource.ComponentK8sResourceService.batch_delete_k8s_resource | console/tests/k8s_resource_service_test.py::K8sResourceDeletionServiceTest |
| console.k8s-resource.reconcile-endpoint | Application Kubernetes resource reconcile endpoint | active | regression | POST /console/teams/{team}/groups/{app}/k8s-resources/reconcile | console/tests/k8s_resource_service_test.py::K8sResourceViewTest |
| console.kubeblocks.app-resource-statistics | KubeBlocks 集群请求携带 app id 以支持资源统计 | active | regression | console.services.kubeblocks_service.KubeBlocksService._build_cluster_request | console/tests/kubeblocks_cluster_validation_test.py::KubeBlocksCreateFlowTests.test_build_cluster_request_includes_app_id_for_resource_statistics |
| console.kubeblocks.backup-repo.ready-guard | 使用 KubeBlocks 备份仓库前校验就绪状态 | active | regression | console.services.kubeblocks_service.KubeBlocksService.ensure_backup_repo_ready_for_use | console/tests/kubeblocks_backup_repo_test.py::KubeBlocksBackupRepoServiceTests.test_ensure_backup_repo_ready_for_use_rejects_prechecking_repo<br>console/tests/kubeblocks_backup_repo_test.py::KubeBlocksBackupRepoServiceTests.test_ensure_backup_repo_ready_for_use_accepts_ready_repo<br>console/tests/kubeblocks_backup_repo_test.py::KubeBlocksBackupRepoServiceTests.test_ensure_backup_repo_ready_for_use_rejects_missing_live_repo<br>console/tests/kubeblocks_cluster_validation_test.py::KubeBlocksCreateFlowTests.test_create_cluster_returns_backup_repo_not_ready_message |
| console.kubeblocks.backup-repo.team-create | 创建团队 KubeBlocks 备份仓库 | active | regression | console.services.kubeblocks_service.KubeBlocksService.create_backup_repo | console/tests/kubeblocks_backup_repo_test.py::KubeBlocksBackupRepoServiceTests.test_create_backup_repo_prefixes_namespace_and_does_not_store_secret_values<br>console/tests/kubeblocks_backup_repo_test.py::KubeBlocksBackupRepoServiceTests.test_create_backup_repo_defaults_to_prechecking_when_region_phase_is_empty<br>console/tests/kubeblocks_backup_repo_test.py::KubeBlocksBackupRepoServiceTests.test_create_backup_repo_rejects_existing_region_repo_name_even_if_deleted |
| console.kubeblocks.backup-repo.team-delete | 删除团队 KubeBlocks 备份仓库 | active | regression | console.services.kubeblocks_service.KubeBlocksService.delete_backup_repo | console/tests/kubeblocks_backup_repo_test.py::KubeBlocksBackupRepoServiceTests.test_delete_backup_repo_shows_clear_message_when_in_use |
| console.kubeblocks.backup-repo.team-list | 列出团队 KubeBlocks 备份仓库并合并实时状态 | active | regression | console.services.kubeblocks_service.KubeBlocksService.get_team_backup_repos | console/tests/kubeblocks_backup_repo_test.py::KubeBlocksBackupRepoServiceTests.test_list_backup_repos_merges_live_status_from_region<br>console/tests/kubeblocks_backup_repo_test.py::KubeBlocksBackupRepoServiceTests.test_list_backup_repos_keeps_failed_live_status<br>console/tests/kubeblocks_backup_repo_test.py::KubeBlocksBackupRepoServiceTests.test_list_backup_repos_marks_missing_when_region_resource_disappears |
| console.kubeblocks.backup-repo.team-ownership | 校验 KubeBlocks 备份仓库团队归属 | active | regression | console.services.kubeblocks_service.KubeBlocksService.ensure_backup_repo_belongs_to_team | console/tests/kubeblocks_backup_repo_test.py::KubeBlocksBackupRepoServiceTests.test_ensure_backup_repo_belongs_to_team_rejects_other_team_repo |
| console.kubeblocks.cluster-resource-validation | 校验 KubeBlocks 集群资源请求 | active | regression | console.services.kubeblocks_service.KubeBlocksService.validate_cluster_params | console/tests/kubeblocks_cluster_validation_test.py::KubeBlocksClusterValidationTests |
| console.kubeblocks.create-credential-sync | 创建 KubeBlocks 组件时同步连接凭据 | active | regression | console.services.kubeblocks_service.KubeBlocksService.create_complete_kubeblocks_component | console/tests/kubeblocks_cluster_validation_test.py::KubeBlocksCreateFlowTests |
| console.lang-version.proxy-upload | 代理旧版语言包上传接口 | active | regression | console.views.enterprise.UploadLongVersion.post | console/tests/lang_version_proxy_test.py::UploadLongVersionProxyViewTests |
| console.logging.default-no-debug-noise | 默认控制台日志过滤调试噪音 | active | regression | goodrain_web.settings.LOGGING | console/tests/logging_config_test.py::LoggingConfigTests.test_default_logger_level_defaults_to_info<br>console/tests/logging_config_test.py::LoggingConfigTests.test_ip_formatter_uses_record_level_name |
| console.logging.safe-exception-traceback | 保留脱敏异常链与堆栈并兼容原日志格式 | active | regression | goodrain_web.log_formatter.IPFormatter.format | console/tests/logging_config_test.py::SafeExceptionLoggingTests |
| console.login-security.admin-api | Login security admin API | retired | integration | console.views.login_security.LoginSecurityConfigView | console/tests/login_security_view_test.py::LoginSecurityConfigViewTests |
| console.login-security.configuration | Login security configuration | retired | unit | console.services.login_security_service.LoginSecurityConfigService | console/tests/login_security_service_test.py::LoginSecurityConfigServiceTests |
| console.login-security.failure-lock | Login failure lockout | active | unit | console.services.login_security_service.LoginAttemptService | console/tests/login_attempt_service_test.py::LoginAttemptServiceTests |
| console.login-security.login-enforcement | Login CAPTCHA and lock enforcement | active | regression | console.views.jwt_token_view.JWTTokenView | console/tests/jwt_token_view_test.py::JWTTokenViewSecurityTests |
| console.login-security.plugin-configuration | Plugin-backed login security configuration | active | regression | console.services.login_security_service.LoginSecurityConfigService | console/tests/login_security_service_test.py::LoginSecurityConfigServiceTests |
| console.login.source-url | 登录来源地址遵循请求来源与路由模式 | active | regression | GET /console/checksource | console/tests/check_source_view_test.py::CheckSourceViewTests |
| console.market-app.create-template-scope-name | 按发布范围和团队检查应用市场模板重名 | active | regression | console.services.market_app_service.MarketAppService.create_rainbond_app | console/tests/market_app_service_test.py::MarketAppServiceCreateRainbondAppTests |
| console.market-app.delete-version-endpoint | 删除应用市场应用版本 | active | regression | console.views.center_pool.apps.AppVersionUDView.delete | console/tests/market_app_service_test.py::CenterPoolAppVersionViewTests |
| console.market-app.install-default-storage-class | 应用市场安装使用平台默认存储类 | active | regression | console.services.market_app.new_components.NewComponents._template_to_volumes | console/tests/market_app_storage_test.py::MarketAppDefaultStorageClassTests.test_resolve_market_default_volume_type_prefers_configured_storage_class<br>console/tests/market_app_storage_test.py::MarketAppDefaultStorageClassTests.test_template_to_volumes_uses_configured_default_storage_class |
| console.market-app.install-unlimited-resources | 市场发布和安装保留不限制资源 | active | regression | console.services.share_services.ShareService.query_share_service_info / console.services.market_app.new_components.NewComponents._template_to_component / console.services.market_app_service.MarketAppService.__init_component_from_market_app / console.services.app_import_and_export_service.AppImportService.__normalize_import_component_template | console/tests/service_share_test.py::ShareServiceQueryResourceLimitTestCase.test_query_share_service_info_preserves_unlimited_resource_limits<br>console/tests/market_app_update_components_test.py::MarketAppNewComponentsResourceLimitTests.test_template_to_component_preserves_explicit_unlimited_cpu_and_memory<br>console/tests/market_app_service_test.py::MarketAppServiceResourceLimitTests.test_init_component_from_market_app_preserves_explicit_unlimited_cpu_and_memory<br>console/tests/app_import_and_export_service_test.py::AppImportServiceMetadataTestCase.test_save_enterprise_import_info_preserves_explicit_unlimited_resources |
| console.market-app.k8s-attribute-extra-fields | 忽略组件 K8s 属性模板元数据 | active | regression | console.services.market_app.component.Component._update_component_k8s_attributes | console/tests/market_app_component_test.py::MarketAppComponentPortTests.test_update_k8s_attribute_ignores_template_metadata_fields |
| console.market-app.local-snapshot-offline-upgrade | 离线模式检测本地快照升级 | active | regression | console.services.market_app_service.MarketAppService.get_market_apps_in_app | console/tests/market_app_service_test.py::MarketAppServiceOfflineUpgradeTests::test_local_snapshot_offline_upgrade_is_detected<br>console/tests/market_app_service_test.py::MarketAppServiceOfflineUpgradeTests::test_local_snapshot_versions_still_use_local_repository_when_offline |
| console.market-app.manual-build-preserves-port-alias | 手动构建保留应用市场端口别名 | active | regression | console.services.app_actions.app_deploy.AppDeployService.deploy / MarketService.update_port_data | console/tests/app_deploy_test.py::MarketServiceBuildBoundaryRegressionTests |
| console.market-app.normalize-template-env-values | 应用模板环境变量同步前转换为字符串 | active | regression | console.services.market_app.new_components.NewComponents._template_to_envs | console/tests/test_none_group_envs.py::TemplateToEnvsNoneProcessingTests::test_numeric_inner_port_values_are_strings_for_region_sync<br>console/tests/test_none_group_envs.py::TemplateToEnvsNoneProcessingTests::test_numeric_outer_port_values_are_strings_for_region_sync |
| console.market-app.persist-ports-before-tcp-rules | 导入应用端口保存后再创建 TCP 访问策略 | active | regression | console.services.market_app_service.MarketAppService.install_service | console/tests/market_app_service_test.py::MarketAppServicePortPersistenceTests::test_save_outer_tcp_ports_creates_gateway_rules_after_persisting_ports |
| console.market-app.preserve-component-history | 组件库更新保留组件身份及升级历史 | active | regression | console.repositories.service_repo.ServiceRepo.bulk_update | console/tests/app_version_test.py::MarketComponentHistoryPreservationTests |
| console.market-app.restore-preserves-volume-capacity-on-storage-fallback | 市场恢复在存储类型回退时保留卷容量 | active | regression | console.services.market_app.new_components.NewComponents._template_to_volumes | console/tests/market_app_storage_test.py::MarketAppDefaultStorageClassTests.test_template_to_volumes_preserves_capacity_when_storage_type_changes |
| console.market-app.restore-volume-capacity-helper | resolve_market_restore_volume_settings 在存储类型变化时保留容量 | active | regression | console.services.app_config.volume_service.AppVolumeService.resolve_market_restore_volume_settings | console/tests/market_app_storage_test.py::MarketAppDefaultStorageClassTests.test_resolve_market_restore_volume_settings_preserves_capacity_when_storage_type_changes |
| console.market-app.skip-default-domain-for-gray-install | Skip default domain creation for gray market installs | active | regression | console.services.market_app_service.MarketAppService.__save_port | console/tests/market_app_service_test.py::MarketAppServicePortPersistenceTests.test_save_outer_port_skips_default_domain_for_gray_install |
| console.market-app.upgrade-share-image-fallback | Market App Upgrade Share Image Fallback | active | regression | console.services.market_app.update_components | console/tests/market_app_update_components_test.py::MarketAppUpdateComponentsCompatibilityTests.test_create_update_components_falls_back_to_image_when_share_image_missing |
| console.market-app.version-order-desc | 应用市场版本按新到旧排序 | active | regression | console.services.market_app_service.MarketAppService._patch_rainbond_app_versions | console/tests/market_app_service_test.py::MarketAppVersionOrderingTests |
| console.market-app.vm-disk-imports-from-template | 市场应用安装从 VM 模板生成磁盘导入配置 | active | regression | console.services.market_app.new_components.NewComponents._template_to_k8s_attributes | console/tests/market_app_update_components_test.py::MarketAppNewComponentsVMK8sAttrsTests.test_template_to_k8s_attributes_backfills_vm_runtime_attrs_from_vm_block |
| console.market-app.vm-runtime-status-guard | 虚拟机平台异常时禁止安装虚拟机模板 | active | regression | console.services.market_app_service.MarketAppService.install_app | console/tests/market_app_service_test.py::MarketAppServiceVMGuardTests |
| console.market-app.vm-template-dynamic-pod-ip | 从应用模板创建虚拟机时使用动态 Pod IP | active | regression | console.services.market_app.new_components.NewComponents._template_to_k8s_attributes | console/tests/market_app_update_components_test.py::MarketAppNewComponentsVMK8sAttrsTests.test_template_to_k8s_attributes_drops_fixed_pod_ip_for_vm |
| console.market-build.template-update-time | 批量构建市场组件时保留模板更新时间 | active | regression | console.services.app_actions.app_manage.AppManageService.deploy_services_info | console/tests/app_manage_test.py::AppManageMarketBuildPreferenceTests.test_deploy_market_component_uses_version_update_time_after_loading_template_json |
| console.market-client.auth-missing | 将 401 应用市场错误转换为缺少 token 的服务异常 | active | regression | console.utils.restful_client.apiException | console/tests/utils/restful_client_test.py::RestfulClientApiExceptionTests.test_api_exception_401 |
| console.market-client.bad-request | 将通用 4xx 应用市场错误转换为参数错误响应 | active | regression | console.utils.restful_client.apiException | console/tests/utils/restful_client_test.py::RestfulClientApiExceptionTests.test_api_exception_generic_4xx |
| console.market-client.default-host | 使用默认回退 host 创建应用市场客户端 | active | regression | console.utils.restful_client.get_market_client | console/tests/utils/restful_client_test.py::RestfulClientFactoryTests.test_get_market_client_uses_default_host |
| console.market-client.deserialize-error | 将应用市场客户端反序列化失败转换为服务异常 | active | regression | console.utils.restful_client.apiException | console/tests/utils/restful_client_test.py::RestfulClientApiExceptionTests.test_api_exception_value_error |
| console.market-client.host-config | 使用显式 host 和认证头创建应用市场客户端 | active | regression | console.utils.restful_client.get_market_client | console/tests/utils/restful_client_test.py::RestfulClientFactoryTests.test_get_market_client_uses_explicit_host |
| console.market-client.not-found | 将 404 应用市场错误转换为资源不存在异常 | active | regression | console.utils.restful_client.apiException | console/tests/utils/restful_client_test.py::RestfulClientApiExceptionTests.test_api_exception_404 |
| console.market-client.permission-denied | 将 403 应用市场错误转换为商店权限异常 | active | regression | console.utils.restful_client.apiException | console/tests/utils/restful_client_test.py::RestfulClientApiExceptionTests.test_api_exception_403 |
| console.market-client.server-error | 将通用 5xx 应用市场错误转换为兜底服务异常 | active | regression | console.utils.restful_client.apiException | console/tests/utils/restful_client_test.py::RestfulClientApiExceptionTests.test_api_exception_generic_5xx |
| console.market.app-model-versions-local | Market App Model Versions Local | active | regression | console.services.mcp_query_service.call_tool[console.market.app-model-versions-local] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_query_app_model_versions_for_local_returns_versions |
| console.market.cloud-app-models | Market Cloud App Models | active | regression | console.services.mcp_query_service.call_tool[console.market.cloud-app-models] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_query_cloud_app_models_returns_market_templates |
| console.market.cloud-markets | Market Cloud Markets | active | regression | console.services.mcp_query_service.call_tool[console.market.cloud-markets] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_query_cloud_markets_returns_market_list |
| console.market.install-app-model-cloud | Market Install App Model Cloud | active | regression | console.services.mcp_query_service.call_tool[console.market.install-app-model-cloud] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_install_app_model_for_cloud_calls_market_app_service |
| console.market.local-app-models | Market Local App Models | active | regression | console.services.mcp_query_service.call_tool[console.market.local-app-models] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_query_local_app_models_returns_paginated_templates |
| console.mcp.ai-engine-region-client | AI Engine 安全 Region 客户端 | active | unit | www.apiclient.regionapi.RegionInvokeApi.request_plugin_backend | console/tests/ai_engine_region_client_test.py::AIEngineRegionClientTests |
| console.mcp.ai-engine-security | AI Engine MCP 安全边界 | active | regression | console.services.ai_engine_service.AIEngineProxyService | console/tests/mcp_ai_engine_security_test.py::AIEngineSecurityAndResponseTests |
| console.mcp.ai-engine-service | AI Engine MCP 代理服务 | active | unit | console.services.ai_engine_service.AIEngineProxyService | console/tests/mcp_ai_engine_service_test.py::AIEngineProxyServiceTests |
| console.mcp.ai-engine-tool-catalog | AI Engine MCP 工具目录契约 | active | unit | console.services.mcp_ai_engine_tools.MCPAIEngineTools | console/tests/mcp_ai_engine_tools_test.py::MCPAIEngineToolContractTests |
| console.mcp.app-health-overview | MCP 应用健康总览工具 | active | unit | console.services.mcp_query_service.call_tool[console.mcp.app-health-overview] | console/tests/mcp_query_health_overview_test.py |
| console.mcp.config-file-update-content | Preserve omitted config file update content | active | regression | console.services.mcp_query_service.MCPQueryService.manage_component_storage | console/tests/mcp_config_file_update_test.py::MCPConfigFileUpdateTests |
| console.mcp.env-conflicts | MCP 环境变量多源冲突检测工具 | active | unit | console.services.mcp_query_service.call_tool[console.mcp.env-conflicts] | console/tests/mcp_query_env_conflicts_test.py |
| console.mcp.http-delete-session | 通过 HTTP 关闭 MCP 会话 | active | regression | console.views.mcp_query.MCPQueryHTTPView.delete | console/tests/mcp_query_view_test.py::MCPQuerySSEViewTests.test_http_delete_accepts_valid_session_token |
| console.mcp.http-expired-jwt | MCP HTTP 接口对过期 JWT 返回 401 | active | regression | console.views.mcp_query.MCPQueryHTTPView.post | console/tests/mcp_query_view_test.py::MCPQuerySSEViewTests.test_http_post_returns_401_for_expired_jwt |
| console.mcp.http-initialize | 通过 HTTP 初始化 MCP 会话 | active | regression | console.views.mcp_query.MCPQueryHTTPView.post | console/tests/mcp_query_view_test.py::MCPQuerySSEViewTests.test_http_initialize_returns_json_and_session_header |
| console.mcp.http-tools-list-with-auth | Mcp Http Tools List With Auth | active | regression | console.views.mcp_query.MCPQueryHTTPView | console/tests/mcp_query_view_test.py::MCPQuerySSEViewTests.test_http_post_tools_list_allows_authenticated_request_without_session_header |
| console.mcp.http-tools-sse | 通过 HTTP 端点以 SSE 返回工具列表 | active | regression | console.views.mcp_query.MCPQueryHTTPView.post | console/tests/mcp_query_view_test.py::MCPQuerySSEViewTests.test_http_post_can_return_sse_message_response |
| console.mcp.input-validation-contract | MCP 工具对缺参/查无组件返回清晰原因 | active | regression | console.services.mcp_query_service.call_tool | console/tests/mcp_query_error_contract_test.py::MCPComponentContextErrorTests.test_missing_service_id_returns_invalid_input<br>console/tests/mcp_query_error_contract_test.py::MCPComponentContextErrorTests.test_unknown_component_returns_not_found |
| console.mcp.legacy-sse-endpoint | 打开兼容模式的 SSE MCP 端点 | active | regression | console.views.mcp_query.MCPQuerySSEView.get | console/tests/mcp_query_view_test.py::MCPQuerySSEViewTests.test_get_returns_endpoint_event_for_legacy_sse_clients |
| console.mcp.operation-event-ids | MCP operate_app/upgrade_app 返回操作事件 ID | active | unit | console.services.mcp_query_service.call_tool[console.mcp.operation-event-ids] | console/tests/mcp_query_operation_event_ids_test.py |
| console.mcp.operation-failure-classifier | MCP 操作失败分类器 | active | unit | console.services.mcp_failure_classifier.classify_failure | console/tests/mcp_failure_classifier_test.py |
| console.mcp.operation-failure-context | MCP 操作失败上下文工具 | active | unit | console.services.mcp_query_service.call_tool[console.mcp.operation-failure-context] | console/tests/mcp_query_failure_context_test.py |
| console.mcp.platform-plugin-tools | 平台插件 MCP 工具 | active | unit | console.services.mcp_platform_plugin_tools.MCPPlatformPluginTools | console/tests/mcp_platform_plugin_tools_test.py::MCPPlatformPluginToolContractTests |
| console.mcp.post-message | 向 SSE 会话投递 MCP 消息 | active | regression | console.views.mcp_query.MCPQueryMessageView.post | console/tests/mcp_query_view_test.py::MCPQuerySSEViewTests.test_post_message_enqueues_initialize_response_on_sse_stream |
| console.mcp.runtime-tool-name-snapshot | Generate MCP snapshot from actual public runtime tool names | active | regression | scripts.export_mcp_tools.collect_tools | console/tests/source_maven_dockerfile_selection_test.py::MavenRootDockerfileSelectionTests::test_contract_snapshot_matches_full_runtime_tools_and_expected_filtering |
| console.mcp.serialize-nested-sdk-models | MCP 响应中递归序列化嵌套 SDK 模型 | active | regression | console.services.mcp_query_service.MCPQueryService._serialize_model_item | console/tests/mcp_query_service_test.py::MCPQueryServiceSerializeModelItemTests.test_serialize_model_item_recurses_into_dict_values<br>console/tests/mcp_query_service_test.py::MCPQueryServiceSerializeModelItemTests.test_serialize_model_item_handles_object_with_nested_sdk_attribute |
| console.mcp.structured-tool-error | Mcp Structured Tool Error | active | regression | console.views.mcp_query.MCPQueryHTTPView | console/tests/mcp_query_view_test.py::MCPQuerySSEViewTests.test_http_tool_error_includes_structured_validation_details |
| console.mcp.tool-error-fallback | 任意 MCP 工具失败均返回可解析错误 | active | regression | console.views.mcp_query.MCPQueryRPCMixin._dispatch_rpc | console/tests/mcp_query_error_contract_test.py::MCPToolErrorDispatchTests.test_generic_tool_exception_is_returned_as_parseable_error<br>console/tests/mcp_query_error_contract_test.py::MCPToolErrorDispatchTests.test_region_style_exception_maps_status_and_extracts_message |
| console.mcp.wait-for-build-completion | MCP 构建/部署就绪等待工具 | active | unit | console.services.mcp_query_service.call_tool[console.mcp.wait-for-build-completion] | console/tests/mcp_query_wait_build_test.py |
| console.multi-app.incomplete-detection-guard | 拒绝不完整的多组件检测结果 | active | regression | console.services.multi_app_service.MultiAppService.create_services | console/tests/multi_app_service_test.py::MultiAppServiceTests |
| console.ns-resource.batch-create | Ns Resource Batch Create | active | regression | console.views.team_resources | console/tests/team_resources_test.py::NsResourceDetailViewTestCase.test_post_preserves_partial_success_status_and_payload |
| console.ns-resource.update | 通过 YAML 更新命名空间资源 | active | regression | console.views.team_resources.NsResourceDetailView.put | console/tests/team_resources_test.py::NsResourceDetailViewTestCase.test_put_accepts_yaml_media_type_and_forwards_raw_body<br>console/tests/team_resources_test.py::RegionInvokeApiNsResourceTestCase.test_put_tenant_ns_resource_preserves_custom_content_type |
| console.oauth.auth0-console-integration | Auth0 控制台登录集成 | active | integration | console.views.oauth_identity.OAuthIdentityLogin | console/tests/utils/auth0_api_test.py::Auth0ConsoleIntegrationTests |
| console.oauth.auth0-oidc | 验证 Auth0 OIDC 身份与令牌 | active | unit | console.utils.oauth.auth0_api.Auth0Api.exchange_identity | console/tests/utils/auth0_api_test.py::Auth0ApiTests |
| console.oauth.custom-oauth2 | 自定义 OAuth 2.0 服务地址与自定义路径授权登录 | active | unit | console.utils.oauth.custom_api.CustomOAuth2Api.get_user_info | console/tests/utils/custom_oauth_api_test.py::CustomOAuth2ApiTests |
| console.oauth.custom-oauth2-repo | 自定义 OAuth 端点路径在创建、编辑与启停操作中的持久化保持 | active | integration | console.repositories.oauth_repo.OAuthRepo.create_or_update_oauth_services | console/tests/utils/custom_oauth_api_test.py::CustomOAuthRepoPersistenceTests |
| console.oauth.feishu-console-integration | 飞书控制台登录绑定及可信企业邮箱建号 | active | integration | console.views.oauth_identity.OAuthIdentityComplete.post | console/tests/utils/feishu_api_test.py::FeishuConsoleIntegrationTests |
| console.oauth.feishu-oauth | 飞书固定端点认证和企业身份校验 | active | integration | console.utils.oauth.feishu_api.FeishuApi.exchange_identity | console/tests/utils/feishu_api_test.py::FeishuApiTests |
| console.oauth.gitlab-auto-provisioning | 可信 GitLab OAuth 首次登录自动创建普通用户 | active | regression | console.services.oauth_user_provisioning.provision_gitlab_user | console/tests/oauth_auto_provisioning_test.py<br>console/tests/oauth_compound_migration_test.py::OAuthCompoundMigrationTests |
| console.oauth.gitlab-webhook-url | 规范化 GitLab OAuth Webhook 地址 | active | regression | console.utils.oauth.gitlab_api.GitlabApiV4.create_hook | console/tests/utils/gitlab_api_test.py::GitlabApiV4WebhookTests.test_create_hook_adds_https_scheme_to_bare_host<br>console/tests/utils/gitlab_api_test.py::GitlabApiV4WebhookTests.test_create_hook_supports_protocol_relative_host<br>console/tests/utils/gitlab_api_test.py::GitlabApiV4WebhookTests.test_create_hook_preserves_scheme_and_normalizes_slashes |
| console.oauth.identity-accounts | 外部身份显式绑定及普通用户自动建号 | active | integration | console.services.oauth_identity_accounts.resolve_identity_account | console/tests/oauth_identity_accounts_test.py |
| console.oauth.identity-config | Configure platform identity providers securely | active | integration | console.services.oauth_identity_config.normalize_identity_config | console/tests/oauth_identity_config_test.py |
| console.oauth.identity-flow | 浏览器绑定的一次性身份登录流程 | active | integration | console.services.oauth_identity_flow.complete_identity | console/tests/oauth_identity_flow_test.py |
| console.oauth.identity-http | 身份认证出站请求固定公共 TLS 地址 | active | unit | console.utils.oauth.identity_http.request_json | console/tests/utils/identity_http_test.py::IdentityHTTPTests |
| console.oauth.identity-legacy-guard | 新身份源禁止进入旧认证绑定流程 | active | regression | console.views.oauth.UserOAuthLink.post | console/tests/oauth_identity_flow_test.py |
| console.oauth.identity-schema | Upgrade identity storage without losing legacy data | active | integration | console.management.commands.migrate_oauth_identity_schema.migrate_oauth_identity_schema | console/tests/oauth_identity_schema_test.py |
| console.oauth.instance-create | 创建 OAuth helper 实例并绑定服务与用户上下文 | active | regression | console.utils.oauth.oauth_types.get_oauth_instance | console/tests/utils/oauth_types_test.py::OAuthTypeTests.test_get_oauth_instance |
| console.oauth.kind-flags | 返回基础与 git OAuth helper 的能力标记 | active | regression | console.utils.oauth.base.git_oauth.GitOAuth2Interface.is_git_oauth | console/tests/utils/oauth_base_test.py::OAuthBaseTests.test_oauth_kind_flags |
| console.oauth.missing-access-key-fallback | OAuth Access Key 缺失时按预期回退仓库地址 | active | regression | console.services.app_actions.app_manage.AppManageService.deploy_services_info | console/tests/app_manage_test.py::AppManageBatchActionDeployEventTests.test_deploy_info_falls_back_without_error_log_when_oauth_access_key_is_missing |
| console.oauth.name-scope | OAuth 配置名称按企业公共与个人范围隔离 | active | regression | POST /console/enterprise/{enterprise_id}/oauth/oauth-services | console/tests/oauth_name_scope_test.py |
| console.oauth.reauthorization | Git OAuth 重新授权与安全账号换绑 | active | integration | console.views.oauth.OAuthServerUserAuthorize.post | console/tests/oauth_reauthorization_test.py::OAuthReauthorizationTests |
| console.oauth.service-validation | 使用前校验 OAuth 服务引用 | active | regression | console.repositories.oauth_repo.OAuthRepo.get_oauth_services_by_service_id | console/tests/oauth_repo_validation_test.py::OAuthRepoValidationTestCase.test_get_service_rejects_non_numeric_id_as_not_found<br>console/tests/oauth_repo_validation_test.py::OAuthRepoValidationTestCase.test_update_rejects_deleted_oauth_service_before_reading_home_url |
| console.oauth.session-retry | 创建带重试 HTTP 适配器的 OAuth 会话 | active | regression | console.utils.oauth.base.oauth.OAuth2Interface.set_session | console/tests/utils/oauth_base_test.py::OAuthBaseTests.test_set_session_builds_retrying_requests_session |
| console.oauth.supported-types | 列出支持的 OAuth 服务类型 | active | regression | console.utils.oauth.oauth_types.get_support_oauth_servers | console/tests/utils/oauth_types_test.py::OAuthTypeTests.test_get_support_oauth_servers |
| console.oauth.token-update | 将刷新的 OAuth access/refresh token 持久化到绑定用户 | active | regression | console.utils.oauth.base.oauth.OAuth2Interface.update_access_token | console/tests/utils/oauth_base_test.py::OAuthBaseTests.test_update_access_token_updates_bound_user |
| console.oauth.unsupported-type | 拒绝不支持的 OAuth 服务类型 | active | regression | console.utils.oauth.oauth_types.get_oauth_instance | console/tests/utils/oauth_types_test.py::OAuthTypeTests.test_get_oauth_instance_unsupported_type |
| console.oauth.user-binding | 将 OAuth 服务和用户对象绑定到 helper 实例 | active | regression | console.utils.oauth.base.oauth.OAuth2Interface.set_oauth_user | console/tests/utils/oauth_base_test.py::OAuthBaseTests.test_set_oauth_user_and_service |
| console.openapi.helm-chart-query-schema | Helm Chart GET 参数使用查询序列化器 | active | regression | openapi.views.apps.apps.HelmChart.get | console/tests/openapi_swagger_test.py::OpenAPISwaggerMetadataTests.test_helm_chart_get_declares_query_serializer_without_request_body |
| console.openapi.image-component-authorized-app-context | 镜像组件创建使用已授权的路由应用上下文 | active | regression | openapi.views.apps.apps.ListAppServicesView.post | console/tests/openapi_image_app_context_test.py::OpenAPIImageAppContextTests |
| console.openapi.region-service-inspection | Region services resolve enterprise team aliases | active | regression | openapi.views.apps.apps.GetServiceInfoView.get | console/tests/quality_gate_regression_test.py::RegionServiceInspectionTests |
| console.operator-managed.scoped-application-lookup | Operator资源读取校验应用存在及团队区域归属 | active | regression | console.services.group_service.GroupService.get_watch_managed_data | console/tests/operator_managed_app_scope_test.py::OperatorManagedAppScopeTestCase |
| console.operator-managed.skip-kubeblocks-services | Skip KubeBlocks services during operator-managed component import | active | regression | console.services.group_service.GroupService.get_watch_managed_data | console/tests/group_service_test.py::GroupServiceOperatorManagedTests |
| console.package-component.auto-create-flow | 执行制品包组件自动创建全流程 | active | regression | console.services.package_component_service.auto_create_component | console/tests/package_component_service_test.py::PackageComponentServiceTests.test_auto_create_component_runs_full_package_flow |
| console.package-component.check-request-failure | 制品包组件检测请求失败时拦截创建 | active | regression | console.services.package_component_service.auto_create_component | console/tests/package_component_service_test.py::PackageComponentServiceTests.test_auto_create_component_rejects_check_request_failure |
| console.package-component.current-event-source | Expose the current package event in build source metadata | active | regression | MCPQueryService.get_component_build_source | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests::test_get_component_build_source_exposes_current_package_event |
| console.package-component.deploy-failure | 制品包组件部署失败时拦截创建 | active | regression | console.services.package_component_service.auto_create_component | console/tests/package_component_service_test.py::PackageComponentServiceTests.test_auto_create_component_rejects_deploy_failure |
| console.package-component.duplicate-name-guard | 制品包组件创建时拦截重复英文名 | active | regression | console.services.package_component_service.auto_create_component | console/tests/package_component_service_test.py::PackageComponentServiceTests.test_auto_create_component_rejects_duplicate_k8s_component_name |
| console.package-component.multi-service-guard | 单组件流程中拦截多组件制品包检测结果 | active | regression | console.services.package_component_service.auto_create_component | console/tests/package_component_service_test.py::PackageComponentServiceTests.test_auto_create_component_rejects_multi_service_package |
| console.package-component.replace-concurrency-guard | Prevent concurrent package source replacement | active | regression | PackageComponentService.replace_component | console/tests/package_component_service_test.py::PackageComponentServiceTests::test_replace_component_rejects_stale_expected_event |
| console.package-component.replace-existing-flow | Replace an existing package component in place | active | integration | PackageComponentService.replace_component | console/tests/package_component_service_test.py::PackageComponentServiceTests::test_replace_component_reuses_service_id_and_triggers_build |
| console.package-component.replace-idempotent | Return a no-op for an already current package event | active | regression | PackageComponentService.replace_component | console/tests/package_component_service_test.py::PackageComponentServiceTests::test_replace_component_is_idempotent_for_current_event |
| console.package-component.replace-source-guard | Reject package replacement for non-package components | active | unit | PackageComponentService.replace_component | console/tests/package_component_service_test.py::PackageComponentServiceTests::test_replace_component_rejects_non_package_component |
| console.package-component.replace-sync-failure-rollback | Restore package source after synchronous build dispatch failure | active | regression | PackageComponentService.replace_component | console/tests/package_component_service_test.py::PackageComponentServiceTests::test_replace_component_restores_source_when_build_dispatch_fails |
| console.package-component.replace-tool | Expose package replacement through the MCP tool contract | active | integration | MCPQueryService.replace_component_package | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests::test_replace_component_package_calls_package_service |
| console.package-component.replace-upload-owner-guard | Reject package uploads bound to another component | active | unit | PackageComponentService.replace_component | console/tests/package_component_service_test.py::PackageComponentServiceTests::test_replace_component_rejects_upload_bound_to_another_component |
| console.package-component.require-upload-record | 创建制品包组件前必须存在上传记录 | active | regression | console.services.package_component_service.auto_create_component | console/tests/package_component_service_test.py::PackageComponentServiceTests.test_auto_create_component_requires_existing_upload_record |
| console.package-component.upload-missing | 制品包列表为空时拦截组件创建 | active | regression | console.services.package_component_service.auto_create_component | console/tests/package_component_service_test.py::PackageComponentServiceTests.test_auto_create_component_requires_uploaded_package_list |
| console.package-create.group-id-validation | 校验包组件应用 ID | active | regression | console.views.app_create.source_code.PackageCreateView.post | console/tests/package_create_view_test.py::PackageCreateViewGroupIdTests |
| console.package-upload.archive-reuse | Package Upload Archive Reuse | active | regression | console.services.package_upload_tool_service | console/tests/package_upload_tool_service_test.py::PackageUploadToolServiceTests.test_prepare_upload_archive_reuses_supported_package_file |
| console.package-upload.archive-zip-dir | Package Upload Archive Zip Dir | active | regression | console.services.package_upload_tool_service | console/tests/package_upload_tool_service_test.py::PackageUploadToolServiceTests.test_prepare_upload_archive_zips_directory |
| console.package-upload.delete | Package Upload Delete | active | regression | console.services.mcp_query_service.call_tool[console.package-upload.delete] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_delete_package_upload_delegates_to_upload_tool_service |
| console.package-upload.delete-flow | Package Upload Delete Flow | active | regression | console.services.package_upload_tool_service | console/tests/package_upload_tool_service_test.py::PackageUploadToolServiceTests.test_delete_upload_cleans_remote_dir_and_marks_record |
| console.package-upload.file | Package Upload File | active | regression | console.services.mcp_query_service.call_tool[console.package-upload.file] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_upload_package_file_delegates_to_upload_tool_service |
| console.package-upload.init | Package Upload Init | active | regression | console.services.mcp_query_service.call_tool[console.package-upload.init] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_init_package_upload_delegates_to_upload_tool_service |
| console.package-upload.init-flow | Package Upload Init Flow | active | regression | console.services.package_upload_tool_service | console/tests/package_upload_tool_service_test.py::PackageUploadToolServiceTests.test_init_upload_creates_remote_dir_and_record |
| console.package-upload.last-record-empty | 无上传记录时返回空状态 | active | regression | console.views.app_create.source_code.UploadRecordLastView.get | console/tests/package_upload_view_test.py::UploadRecordLastViewTests.test_get_keeps_existing_upload_record_response<br>console/tests/package_upload_view_test.py::UploadRecordLastViewTests.test_get_returns_empty_result_without_logging_when_record_is_missing |
| console.package-upload.local-package | Package Upload Local Package | active | regression | console.services.mcp_query_service.call_tool[console.package-upload.local-package] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_component_from_local_package_calls_upload_tool_service |
| console.package-upload.local-package-flow | Package Upload Local Package Flow | active | regression | console.services.package_upload_tool_service | console/tests/package_upload_tool_service_test.py::PackageUploadToolServiceTests.test_auto_create_component_from_local_path_runs_full_flow |
| console.package-upload.local-path-create-schema | create_component_from_local_package 工具 schema 暴露服务端本地路径指引 | active | regression | console.services.mcp_query_service.list_tools[console.package-upload.local-path-create-schema] | console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_create_component_from_local_package_tool_schema_exposes_server_side_local_path_guidance |
| console.package-upload.local-path-missing-details | _normalize_local_path 在路径缺失时抛出结构化详情 | active | regression | console.services.package_upload_tool_service.PackageUploadToolService._normalize_local_path | console/tests/package_upload_tool_service_test.py::PackageUploadToolServiceTests.test_normalize_local_path_raises_structured_details_when_path_missing |
| console.package-upload.local-path-required-details | _normalize_local_path 在路径为空时抛出结构化详情 | active | regression | console.services.package_upload_tool_service.PackageUploadToolService._normalize_local_path | console/tests/package_upload_tool_service_test.py::PackageUploadToolServiceTests.test_normalize_local_path_raises_structured_details_when_path_empty |
| console.package-upload.local-path-schema | Package Upload Local Path Schema | active | regression | console.services.mcp_query_service.call_tool[console.package-upload.local-path-schema] | console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_upload_package_file_tool_schema_exposes_local_path_guidance |
| console.package-upload.missing-event-record | 上传记录不存在时拒绝包组件变更 | active | regression | console.views.app_create.source_code.PackageCreateView | console/tests/package_upload_view_test.py::PackageCreateViewTests.test_post_returns_404_before_creating_component_when_upload_record_is_missing<br>console/tests/package_upload_view_test.py::PackageCreateViewTests.test_put_returns_404_before_updating_component_when_upload_record_is_missing |
| console.package-upload.rainskills-tool-visibility | RainSkills 工具发现隐藏服务端本地软件包工具 | active | regression | console.services.mcp_query_service.list_tools[console.package-upload.rainskills-tool-visibility] | console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_rainskills_hides_server_local_package_tools_only_from_discovery |
| console.package-upload.record-required-params | 校验软件包上传记录查询参数 | active | regression | console.views.app_create.source_code.PackageUploadRecordView.get | console/tests/package_upload_view_test.py::PackageUploadRecordViewTests.test_get_rejects_missing_event_id_before_calling_region |
| console.package-upload.status | Package Upload Status | active | regression | console.services.mcp_query_service.call_tool[console.package-upload.status] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_package_upload_status_delegates_to_upload_tool_service |
| console.package-upload.status-flow | Package Upload Status Flow | active | regression | console.services.package_upload_tool_service | console/tests/package_upload_tool_service_test.py::PackageUploadToolServiceTests.test_get_upload_status_reads_packages_and_updates_record |
| console.package-upload.upload-flow | Package Upload Upload Flow | active | regression | console.services.package_upload_tool_service | console/tests/package_upload_tool_service_test.py::PackageUploadToolServiceTests.test_upload_package_uploads_archive_and_returns_status |
| console.performance.response-timing | 响应以固定数值暴露请求与Region累计耗时且不改变日志及业务返回 | active | regression | goodrain_web.performance.PerformanceTimingMiddleware | console/tests/performance_timing_test.py::PerformanceTimingMiddlewareTestCase |
| console.permissions.concurrent-initialization | 多进程幂等同步权限元数据 | active | regression | console.repositories.perm_repo.PermsRepo._sync_permission_settings | console/tests/perm_repo_performance_test.py::PermsRepoPerformanceTests.test_changed_permissions_sync_idempotently_within_the_check_interval |
| console.platform-overview.absolute-metrics | Historical absolute usage in platform overview metrics | active | regression | console.services.platform_overview_service.PlatformOverviewService.get_metrics | console/tests/platform_overview_absolute_test.py |
| console.platform-overview.aggregate | 平台总览聚合、已启用插件与真实集群版本 | active | unit | console.services.platform_overview_service.PlatformOverviewService | console/tests/platform_overview_service_test.py::PlatformOverviewServiceTest<br>console/tests/platform_overview_service_test.py::PlatformPluginInstalledOnlyTest |
| console.platform-overview.http-api | Platform overview HTTP API | active | regression | console.views.platform_overview | console/tests/platform_overview_view_test.py::PlatformOverviewViewTest |
| console.platform-overview.team-usage | 基于实际监控用量的团队资源排行 | active | regression | console.services.platform_overview_service.PlatformOverviewService._fetch_team_ranking | console/tests/platform_overview_team_usage_test.py::PlatformOverviewTeamUsageTest |
| console.platform-overview.team-usage-compatibility | 配置排行与团队实际用量兼容 | active | regression | console.services.platform_overview_service.PlatformOverviewService._build_team_rankings | console/tests/platform_overview_team_usage_compat_test.py::PlatformOverviewTeamUsageCompatibilityTests |
| console.platform-plugin.batch-install-metadata | 批量读取插件最新安装元数据 | active | regression | console.services.platform_plugin_service.PlatformPluginService.list_platform_plugins | console/tests/platform_plugin_read_optimization_test.py::PlatformPluginInstallationBatchTests |
| console.platform-plugin.coalesced-catalog-reads | 安全合并插件目录与架构并发读取 | active | regression | console.services.platform_plugin_service.PlatformPluginService | console/tests/platform_plugin_read_optimization_test.py::PlatformPluginReadCacheTests |
| console.platform-plugin.monitoring-backend-registration | 监控插件前后端共用自身 HTTP 服务，不误选 Grafana 或 Redis 依赖 | active | regression | console.services.rbd_plugin_sync_service.RBDPluginSyncService.reconcile | console/tests/rbd_plugin_sync_service_test.py::RBDPluginSyncServiceTests.test_monitoring_plugin_uses_own_api_when_depending_on_grafana_and_redis<br>console/tests/rbd_plugin_sync_service_test.py::RBDPluginSyncServiceTests.test_monitoring_plugin_with_only_redis_dependency_registers_own_api<br>console/tests/rbd_plugin_sync_service_test.py::RBDPluginSyncServiceTests.test_monitoring_backend_uses_selected_frontend_port_instead_of_hardcoded_port |
| console.platform-plugin.scoped-component-domain-reads | 按租户应用和区域限定插件组件与域名读取 | active | integration | console.services.plugin_service.RainbondPluginService.list_plugins | console/tests/rbd_plugin_service_test.py::PluginRelationScopeTests<br>console/tests/rbd_plugin_service_test.py::PluginScopedReadIntegrationTests |
| console.platform-plugin.vm-access-url-fallback | 从前端组件访问地址回填官方虚拟机插件访问前缀 | active | regression | console.services.plugin_service.RainbondPluginService.list_plugins | console/tests/rbd_plugin_service_test.py::RainbondPluginServiceTests.test_official_vm_plugin_uses_frontend_component_access_url_when_region_urls_missing |
| console.platform-plugin.vm-runtime-status-guard | 校验虚拟机平台插件运行状态 | active | regression | console.services.platform_plugin_service.PlatformPluginService.ensure_vm_plugin_running | console/tests/platform_plugin_service_test.py::PlatformPluginServiceTests.test_ensure_vm_plugin_running_rejects_non_running_status |
| console.plugin-build.infer-arch | Infer plugin build architecture from region chaos nodes | active | regression | console.services.plugin_build_arch.resolve_plugin_build_arch | console/tests/plugin_build_arch_test.py::PluginBuildArchTests |
| console.plugin.delete-by-sid | 按组件 ID 删除其全部插件关联 | active | regression | console.repositories.plugin.service_plugin_repo.AppPluginRelationRepo.delete_by_sid | console/tests/service_plugin_repo_delete_by_sid_test.py::DeleteBySidTest.test_delete_by_sid_deletes_matching_relations |
| console.plugin.downstream-port-config | 下游端口配置从 ORM 模型对象读取目标组件属性 | active | regression | console.services.plugin.app_plugin.AppPluginService.create_plugin_cfg_4marketsvc | console/tests/app_plugin_downstream_port_test.py::CreatePluginCfg4MarketsvcDownstreamPortTest.test_downstream_port_reads_dest_service_attributes |
| console.plugin.missing-context-not-found | 缺失插件上下文返回404并保留归属检查 | active | regression | console.views.plugin.base.PluginBaseView.initial | console/tests/plugin_missing_context_test.py::PluginMissingContextTests |
| console.pod.detail | Pod Detail | active | regression | console.services.mcp_query_service.call_tool[console.pod.detail] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_pod_detail_returns_runtime_diagnostics |
| console.pod.detail-kubeblocks | Pod Detail Kubeblocks | active | regression | console.services.mcp_query_service.call_tool[console.pod.detail-kubeblocks] | console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_pod_detail_uses_kubeblocks_endpoint_for_kubeblocks_component |
| console.port-inner.env-sync-idempotent | Treat duplicate region env create as idempotent during inner port enable | active | regression | console.services.app_config.env_service.AppEnvVarService.add_service_env_var | console/tests/env_service_region_idempotency_test.py::EnvServiceRegionIdempotencyTests.test_add_service_env_var_updates_region_when_env_already_exists<br>console/tests/env_service_region_idempotency_test.py::EnvServiceRegionIdempotencyTests.test_add_service_env_var_retries_add_when_region_update_reports_record_not_found<br>console/tests/env_service_region_idempotency_test.py::EnvServiceRegionIdempotencyTests.test_add_service_env_var_treats_second_add_conflict_as_success |
| console.rainskills-audit-migration-repair | Rainskills 审计迁移修复 | active | unit | python manage.py repair_legacy_schema --apps console [--plan] | console/tests/legacy_schema_repair_test.py::RepairInitialMigrationTests |
| console.rainskills-audit-strict-startup | Rainskills 严格审计启动门禁 | active | regression | entrypoint repair plan and strict MCP write audit | console/tests/entrypoint_test.py::EntrypointGunicornTest.test_database_startup_plans_repairs_before_applying_and_migrating<br>console/tests/rainskills_audit_service_test.py::RainSkillsAuditServiceSafetyTests.test_confirmation_metadata_is_required_by_default<br>console/tests/mcp_query_rainskills_audit_test.py::MCPQueryRainSkillsAuditTests.test_strict_mode_blocks_legacy_mutation_before_tool_execution |
| console.rainskills-audit.transient-terminal-lock-retry | 重试 RainSkills 审计终态瞬时数据库锁 | active | regression | console.services.rainskills_audit_service.RainSkillsAuditService.finalize_failure | console/tests/rainskills_audit_service_test.py::RainSkillsAuditServiceSafetyTests.test_terminal_persistence_retries_transient_database_locks |
| console.rainskills.deployment-report-backpressure | Bound deployment report workers without losing deferred reports | active | regression | RainSkillsDeploymentService.sweep_once | console/tests/rainskills_deployment_service_test.py::RainSkillsDeploymentServiceTests.test_worker_limit_preserves_pending_reports_and_sweeps_fairly<br>console/tests/rainskills_deployment_service_test.py::RainSkillsDeploymentServiceTests.test_report_closes_database_before_network_wait |
| console.random.default-version | 生成默认随机版本标识 | active | regression | console.utils.randomutil.make_default_version | console/tests/utils/randomutil_test.py::RandomUtilTests.test_make_default_version |
| console.realtime-proxy.client-reset-close | WebSocket 连接重置按正常关闭处理 | active | regression | console.utils.realtime_proxy.proxy_websocket_request | console/tests/realtime_proxy_url_test.py::RealtimeProxyUrlTests.test_websocket_proxy_treats_client_connection_reset_as_normal_close |
| console.realtime-proxy.docker-console-subprotocol | Docker 控制台后端使用 webtty 子协议 | active | regression | console.utils.realtime_proxy._backend_websocket_subprotocols | console/tests/realtime_proxy_url_test.py::RealtimeProxyUrlTests.test_docker_console_backend_uses_webtty_subprotocol |
| console.realtime-proxy.docker-console-user-activity | Docker 控制台活动跟踪在用户输入时刷新 | active | regression | console.utils.realtime_proxy.DockerConsoleActivityTracker | console/tests/realtime_proxy_url_test.py::RealtimeProxyUrlTests.test_docker_console_activity_tracker_refreshes_on_user_input |
| console.realtime-proxy.docker-console-user-idle-timeout | Docker 控制台活动跟踪忽略 webtty 心跳 | active | regression | console.utils.realtime_proxy.DockerConsoleActivityTracker | console/tests/realtime_proxy_url_test.py::RealtimeProxyUrlTests.test_docker_console_activity_tracker_ignores_webtty_ping |
| console.realtime-proxy.file-operate-raw-multipart-forward | 文件操作上传原始转发 multipart 请求 | active | regression | console.utils.realtime_proxy.proxy_http_request | console/tests/realtime_proxy_url_test.py::RealtimeProxyUrlTests.test_file_operate_upload_forwards_raw_multipart_body |
| console.realtime-proxy.forward-client-subprotocols | 转发客户端请求的 websocket 子协议 | active | regression | console.utils.realtime_proxy._backend_websocket_subprotocols | console/tests/realtime_proxy_url_test.py::RealtimeProxyUrlTests.test_websocket_proxy_keeps_client_requested_subprotocols |
| console.realtime-proxy.http-forward | 实时代理 HTTP 转发 | active | regression | console.utils.realtime_proxy.proxy_http_request | console/tests/realtime_proxy_url_test.py::RealtimeProxyUrlTests.test_http_proxy_forwards_upload_request_to_region_websocket_service |
| console.realtime-proxy.internal-target-override | 实时代理内部目标覆盖 | active | regression | console.utils.realtime_proxy.build_region_realtime_proxy_url | console/tests/realtime_proxy_url_test.py::RealtimeProxyUrlTests.test_region_proxy_target_prefers_internal_override_for_builtin_region |
| console.realtime-proxy.interrupted-upload | 受控处理客户端中断上传并保留后端故障 | active | regression | console.utils.realtime_proxy.proxy_http_request | console/tests/realtime_proxy_url_test.py::RealtimeProxyUrlTests.test_http_proxy_handles_direct_unreadable_post_error<br>console/tests/realtime_proxy_url_test.py::RealtimeProxyUrlTests.test_http_proxy_returns_bad_request_when_client_upload_is_interrupted<br>console/tests/realtime_proxy_url_test.py::RealtimeProxyUrlTests.test_http_proxy_keeps_backend_connection_errors_visible |
| console.realtime-proxy.multipart-folder-upload-forward | 转发文件夹上传中的重复 multipart 文件字段 | active | regression | console.utils.realtime_proxy.build_multipart_payload | console/tests/realtime_proxy_url_test.py::RealtimeProxyUrlTests.test_multipart_folder_upload_encodes_repeated_file_field |
| console.realtime-proxy.multipart-upload-forward | 实时代理流式转发离线应用上传请求 | active | regression | console.utils.realtime_proxy._should_forward_raw_multipart | console/tests/realtime_proxy_url_test.py::RealtimeProxyUrlTests.test_app_import_upload_forwards_raw_multipart_body |
| console.realtime-proxy.non-terminal-no-user-idle-timeout | 非终端实时代理不触发用户空闲超时 | active | regression | console.utils.realtime_proxy.DockerConsoleActivityTracker | console/tests/realtime_proxy_url_test.py::RealtimeProxyUrlTests.test_non_docker_console_activity_tracker_never_user_idle_expires |
| console.realtime-proxy.output-ack-idle-timeout | 终端消费确认不延长用户空闲时限 | active | regression | console.utils.realtime_proxy.DockerConsoleActivityTracker.mark_client_message | console/tests/realtime_proxy_url_test.py::RealtimeProxyUrlTests |
| console.realtime-proxy.package-build-raw-multipart-forward | 组件构建包上传原始转发 multipart 请求 | active | regression | console.utils.realtime_proxy.proxy_http_request | console/tests/realtime_proxy_url_test.py::RealtimeProxyUrlTests.test_package_build_upload_forwards_raw_multipart_body |
| console.realtime-proxy.region-target-url | 实时代理 Region 目标 URL | active | regression | console.utils.realtime_proxy.build_region_realtime_proxy_url | console/tests/realtime_proxy_url_test.py::RealtimeProxyUrlTests.test_region_proxy_target_keeps_region_websocket_host_for_http |
| console.realtime-proxy.secure-websocket-url | 实时代理安全 WebSocket URL | active | regression | console.utils.realtime_proxy.build_console_realtime_proxy_url | console/tests/realtime_proxy_url_test.py::RealtimeProxyUrlTests.test_console_proxy_url_uses_wss_when_request_is_https |
| console.realtime-proxy.upload-url | 实时代理上传 URL | active | regression | console.services.app_import_and_export_service.get_upload_package_url | console/tests/realtime_proxy_url_test.py::RealtimeProxyUrlTests.test_upload_package_url_returns_console_proxy_path |
| console.realtime-proxy.websocket-idle-timeout | 后端 websocket 使用短读超时检测空闲 | active | regression | console.utils.realtime_proxy.open_backend_websocket | console/tests/realtime_proxy_url_test.py::RealtimeProxyUrlTests.test_backend_websocket_uses_short_read_timeout_for_idle_checks |
| console.realtime-proxy.websocket-url | 实时代理 WebSocket URL | active | regression | console.services.app_actions.app_log.AppWebSocketService.get_event_log_ws | console/tests/realtime_proxy_url_test.py::RealtimeProxyUrlTests.test_websocket_service_returns_console_proxy_url_without_6060 |
| console.region-api.batch-create-error-bean | Region Api Batch Create Error Bean | active | regression | www.apiclient.regionapibaseclient.RegionApiBaseHttpClient._check_status | console/tests/regionapibaseclient_test.py::RegionApiBaseHttpClientTestCase.test_check_status_preserves_batch_create_result_bean_for_coded_errors |
| console.region-api.concurrent-certificate-directory | 并发安全创建区域证书目录 | active | regression | www.apiclient.regionapibaseclient.create_file | console/tests/regionapibaseclient_test.py::RegionApiBaseHttpClientTestCase.test_create_file_tolerates_concurrent_directory_creation |
| console.region-api.domain-conflict-msg | 将上游域名冲突保留为可操作的 409 错误提示 | active | regression | www.apiclient.regionapibaseclient.RegionApiBaseHttpClient._check_status | console/tests/regionapibaseclient_test.py::RegionApiBaseHttpClientTestCase.test_check_status_keeps_domain_conflict_as_conflict_error |
| console.region-api.helm-resource-conflict-msg | 将 Helm 资源归属冲突转换为可操作错误提示 | active | regression | www.apiclient.regionapibaseclient.RegionApiBaseHttpClient._check_status | console/tests/regionapibaseclient_test.py::RegionApiBaseHttpClientTestCase.test_check_status_translates_helm_ownership_conflict_to_actionable_msg_show |
| console.region-api.immutable-certificate-bundle | 跨进程安全发布与复用不可变集群证书版本 | active | regression | www.apiclient.certificate_bundle.materialize_certificate_bundle | console/tests/region_certificate_bundle_test.py::RegionCertificateBundleTestCase |
| console.region-api.polling-deadlines | 限制轮询请求的 Region 调用时延 | active | regression | www.apiclient.regionapi.RegionInvokeApi polling reads | console/tests/regionapi_polling_deadline_test.py::RegionApiPollingDeadlineTests<br>console/tests/regionapi_polling_deadline_test.py::KubeBlocksPollingFlowTests |
| console.region-api.proxy-error-pass-through | 对非 Helm 冲突保留原始上游错误信息 | active | regression | www.apiclient.regionapibaseclient.RegionApiBaseHttpClient._check_status | console/tests/regionapibaseclient_test.py::RegionApiBaseHttpClientTestCase.test_check_status_keeps_original_message_for_non_helm_conflicts |
| console.region-api.unavailable-response | Region API 不可达时返回稳定可重试响应 | active | regression | www.apiclient.regionapibaseclient.RegionApiBaseHttpClient._request | console/tests/regionapibaseclient_test.py::RegionApiBaseHttpClientTestCase.test_request_translates_retry_exhaustion_to_stable_retryable_503<br>console/tests/regionapibaseclient_test.py::RegionApiBaseHttpClientTestCase.test_request_classifies_timeout_tls_and_other_transport_failures<br>console/tests/regionapibaseclient_test.py::RegionApiBaseHttpClientTestCase.test_retryable_service_unavailable_response_includes_retry_after |
| console.region-api.upstream-server-error | 统一 Region 上游服务错误 | active | regression | console.views.base.custom_exception_handler | console/tests/regionapibaseclient_test.py::RegionApiBaseHttpClientTestCase.test_region_upstream_server_error_returns_retryable_502<br>console/tests/sentry_config_test.py::test_before_send_groups_region_server_errors_by_normalized_upstream_path |
| console.region-api.vm-snapshot-feature-gate-msg | _check_status 将虚拟机快照功能门禁错误翻译为可操作提示 | active | regression | www.apiclient.regionapibaseclient.RegionApiBaseHttpClient._check_status | console/tests/regionapibaseclient_test.py::RegionApiBaseHttpClientTestCase.test_check_status_translates_snapshot_feature_gate_error_to_actionable_msg_show |
| console.region.list-current-enterprise | 查询当前认证企业的数据中心 | active | regression | console.views.region.QyeryRegionView.get | console/tests/region_view_test.py::QueryRegionViewTests.test_get_uses_authenticated_users_enterprise_without_path_parameter |
| console.region.partial-update-preserves-required-fields | 集群部分更新保留未提交字段 | active | regression | console.repositories.region_repo.RegionRepo.update_enterprise_region | console/tests/region_repo_update_test.py::RegionRepoUpdateTestCase.test_partial_update_preserves_omitted_required_connection_fields |
| console.region.sse-protocol-disconnect | 上游协议中断后平静结束 SSE 流 | active | regression | www.apiclient.regionapi.RegionInvokeApi.sse_proxy | console/tests/regionapi_sse_proxy_test.py::RegionApiSSEProxyTests.test_sse_proxy_ends_cleanly_when_upstream_disconnects |
| console.region.sse-proxy-buffering | SSE proxy disables buffering and forwards idle heartbeats without read-ahead | active | regression | RegionInvokeApi.sse_proxy | console/tests/regionapi_sse_proxy_test.py::RegionApiSSEProxyTests.test_sse_proxy_disables_proxy_buffering_and_preserves_heartbeats |
| console.region.sse-read-timeout | SSE 空闲读取超时后平静结束流 | active | regression | www.apiclient.regionapi.RegionInvokeApi.sse_proxy | console/tests/regionapi_sse_proxy_test.py::RegionApiSSEProxyTests.test_sse_proxy_ends_cleanly_after_idle_read_timeout |
| console.region.sse-utf8-streaming | SSE 分片安全解码 UTF-8 | active | regression | www.apiclient.regionapi.RegionInvokeApi.sse_proxy | console/tests/regionapi_sse_proxy_test.py::RegionApiSSEProxyTests.test_sse_proxy_decodes_utf8_characters_split_across_chunks<br>console/tests/regionapi_sse_proxy_test.py::RegionApiSSEProxyTests.test_sse_proxy_replaces_invalid_trailing_utf8_without_stopping_stream |
| console.region.update-region-config | 依据配置项是否存在选择更新或新增数据中心配置 | active | regression | console.services.region_services.RegionService.update_region_config | console/tests/region_config_update_test.py::UpdateRegionConfigTest.test_update_when_config_exists_passes_dict_value<br>console/tests/region_config_update_test.py::UpdateRegionConfigTest.test_add_when_config_missing_passes_json_string_and_desc |
| console.registry.aliyun-enterprise | 兼容阿里云ACR企业版公网和VPC地址及云API查询 | active | regression | console.services.team_services.TeamService.get_cloud_registry_namespaces | console/tests/registry_service_test.py::AliyunEnterpriseRegistryTestCase |
| console.registry.official-image-name | Official library image name retains tag | active | regression | console.services.team_services.TeamService.get_full_image_name | console/tests/quality_gate_regression_test.py::OfficialRegistryImageNameTests |
| console.request-args.bool-coercion | 将请求中的布尔参数从字符串或布尔值安全转换 | active | regression | console.utils.reqparse.bool_argument | console/tests/utils/reqparse_test.py::BoolArgumentTestCase |
| console.request-args.bool-default-false | 缺失布尔查询参数时返回 false 默认值 | active | regression | console.utils.reqparse.parse_argument | console/tests/utils/reqparse_test.py::ParseArgumentTestCase.test_parse_argument_return_default_false_bool |
| console.request-args.bool-default-true | 为布尔查询参数使用 true 默认值 | active | unit | console.utils.reqparse.parse_argument | console/tests/utils/reqparse_test.py::ParseArgumentTestCase.test_parse_argument_return_default_bool |
| console.request-args.bool-invalid | 拒绝非法布尔查询参数值 | active | unit | console.utils.reqparse.parse_argument | console/tests/utils/reqparse_test.py::ParseArgumentTestCase.test_parse_argument_return_bool_error |
| console.request-args.bool-parse | 解析布尔查询参数 | active | unit | console.utils.reqparse.parse_argument | console/tests/utils/reqparse_test.py::ParseArgumentTestCase.test_parse_argument_return_bool |
| console.request-args.data-parse | 解析请求 data 载荷并处理默认值与必填校验 | active | regression | console.utils.reqparse.parse_item | console/tests/utils/reqparse_test.py::ParseDateTestCase |
| console.request-args.default-type-error | 拒绝类型不匹配的默认请求参数 | active | unit | console.utils.reqparse.parse_argument | console/tests/utils/reqparse_test.py::ParseArgumentTestCase.test_parse_argument_default_error |
| console.request-args.int-missing | 整型查询参数缺失时返回空值 | active | unit | console.utils.reqparse.parse_argument | console/tests/utils/reqparse_test.py::ParseArgumentTestCase.test_not__return_int |
| console.request-args.int-parse | 解析整型查询参数 | active | unit | console.utils.reqparse.parse_argument | console/tests/utils/reqparse_test.py::ParseArgumentTestCase.test_parse_argument_return_int |
| console.request-args.int-required | 要求提供整型查询参数 | active | unit | console.utils.reqparse.parse_argument | console/tests/utils/reqparse_test.py::ParseArgumentTestCase.test_parse_argument_return_int_must |
| console.request-args.int-required-missing | 拒绝缺失的必填整型查询参数 | active | unit | console.utils.reqparse.parse_argument | console/tests/utils/reqparse_test.py::ParseArgumentTestCase.test_not_parse_argument_return_int_must |
| console.request-args.list-default-fallback | 缺失多值查询参数时返回列表默认值 | active | regression | console.utils.reqparse.parse_argument | console/tests/utils/reqparse_test.py::ParseArgumentTestCase.test_parse_argument_return_list_default |
| console.request-args.list-missing | 列表查询参数缺失时返回空值 | active | unit | console.utils.reqparse.parse_argument | console/tests/utils/reqparse_test.py::ParseArgumentTestCase.test_not_get_argument_return_list |
| console.request-args.list-parse | 将重复查询参数解析为列表 | active | unit | console.utils.reqparse.parse_argument | console/tests/utils/reqparse_test.py::ParseArgumentTestCase.test_parse_argument_return_list |
| console.request-args.list-required | 要求提供列表查询参数 | active | unit | console.utils.reqparse.parse_argument | console/tests/utils/reqparse_test.py::ParseArgumentTestCase.test_parse_argument_return_list_must |
| console.request-args.list-required-missing | 拒绝缺失的必填列表查询参数 | active | unit | console.utils.reqparse.parse_argument | console/tests/utils/reqparse_test.py::ParseArgumentTestCase.test_not_parse_argument_return_list_must |
| console.request-args.parse-args-keep-falsy | 解析查询参数映射时保留 falsy 值 | active | regression | console.utils.reqparse.parse_args | console/tests/utils/reqparse_test.py::ParseArgumentTestCase.test_parse_args_keep_falsy_values |
| console.request-args.parse-batch | 按配置批量解析查询参数 | active | unit | console.utils.reqparse.parse_args | console/tests/utils/reqparse_test.py::ParseArgumentTestCase.test_parse_args |
| console.request-args.query-parse | 将查询字符串参数解析为带类型的值 | active | regression | console.utils.reqparse.parse_argument | console/tests/utils/reqparse_test.py::ParseArgumentTestCase |
| console.request-args.string-parse | 解析字符串查询参数 | active | unit | console.utils.reqparse.parse_argument | console/tests/utils/reqparse_test.py::ParseArgumentTestCase.test_parse_argument_return_str |
| console.request-args.type-error | 拒绝不支持的请求参数类型 | active | unit | console.utils.reqparse.parse_argument | console/tests/utils/reqparse_test.py::ParseArgumentTestCase.test_value_type_error |
| console.request-data.dict-parse | 从字典请求体中解析字段 | active | unit | console.utils.reqparse.parse_item | console/tests/utils/reqparse_test.py::ParseDateTestCase.test_parse_dict_data |
| console.request-data.item-parse | 解析单个请求体字段 | active | unit | console.utils.reqparse.parse_item | console/tests/utils/reqparse_test.py::ParseDateTestCase.test_parse_item |
| console.request-data.item-required | 要求提供单个请求体字段 | active | unit | console.utils.reqparse.parse_item | console/tests/utils/reqparse_test.py::ParseDateTestCase.test_parse_item_must |
| console.request-data.item-required-missing | 拒绝缺失的必填请求体字段 | active | unit | console.utils.reqparse.parse_item | console/tests/utils/reqparse_test.py::ParseDateTestCase.test_not_parse_item_must |
| console.request-data.parse-batch | 批量解析请求体数据 | active | unit | console.utils.reqparse.parse_date | console/tests/utils/reqparse_test.py::ParseDateTestCase.test_parse_data |
| console.request-data.parse-date-keep-falsy | 解析请求 data 映射时保留 falsy 值 | active | regression | console.utils.reqparse.parse_date | console/tests/utils/reqparse_test.py::ParseDateTestCase.test_parse_date_keep_falsy_values |
| console.request-data.required-default-error | 缺失请求 data 时抛出默认必填字段错误 | active | regression | console.utils.reqparse.parse_item | console/tests/utils/reqparse_test.py::ParseDateTestCase.test_parse_item_required_uses_default_error_message |
| console.resource-center.pod-logs | 查看资源中心 Pod 日志 | active | regression | console.views.team_resources.ResourceCenterPodLogsView.get | console/tests/team_resources_test.py::ResourceCenterPodLogsViewTestCase.test_get_sends_heartbeat_before_upstream_logs<br>console/tests/regionapi_sse_proxy_test.py::RegionApiSSEProxyTests.test_sse_proxy_passes_region_auth_headers<br>console/tests/regionapi_sse_proxy_test.py::RegionApiSSEProxyTests.test_sse_proxy_rewrites_console_tenant_name_to_region_tenant_name<br>console/tests/regionapi_sse_proxy_test.py::RegionApiSSEProxyTests.test_get_component_pod_log_uses_bounded_read_timeout |
| console.resource-quota.actionable-errors | 安装与启动时保留清晰的团队 CPU 和内存配额提示 | active | regression | console.services.market_app_service.MarketAppService.install_service | console/tests/market_app_service_test.py::MarketAppQuotaErrorTests |
| console.rke2.cluster-install-structured-helm-error | Rainbond 安装失败时返回结构化错误且不进入集成中状态 | active | regression | console.views.rke2.ClusterRKEInstallRB.post | console/tests/rke2_cluster_errors_test.py::ClusterRKEErrorTests.test_cluster_install_returns_structured_helm_error_without_saving_integrating |
| console.rke2.cluster-missing-metadata-404 | 请求的 RKE 集群元数据缺失时返回 404 | active | regression | console.views.rke2.ClusterRKE.get | console/tests/rke2_cluster_errors_test.py::ClusterRKEErrorTests.test_cluster_get_returns_structured_404_when_cluster_metadata_missing |
| console.rke2.helm-subprocess-error-sanitized | 清洗 Rainbond 安装中的 Helm 子进程失败信息 | active | regression | console.utils.k8s_cli.K8sClient.install_rainbond | console/tests/rke2_cluster_errors_test.py::ClusterRKEErrorTests.test_install_rainbond_returns_sanitized_subprocess_error |
| console.rke2.preserve-method-not-allowed | 保留不支持方法响应 | active | regression | console.views.rke2.BaseClusterView.handle_exception | console/tests/rke2_cluster_errors_test.py::ClusterRKEErrorTests.test_cluster_install_get_preserves_method_not_allowed |
| console.runtime.sse-gunicorn-timeout | Gunicorn 超时覆盖一小时 SSE 长连接 | active | regression | entrypoint.sh/Procfile | console/tests/entrypoint_test.py::EntrypointGunicornTest.test_gunicorn_timeout_outlives_one_hour_sse_streams |
| console.runtime.static-precompression | 镜像构建预压缩静态资源并保持原始响应兼容 | active | regression | Dockerfile collectstatic and WhiteNoise compression | console/tests/static_precompression_test.py::StaticPrecompressionTests |
| console.schema.preserve-generated-model-roundtrips | 保留迁移往返数据并拦截已部分删除的列 | active | regression | console.utils.legacy_model_roundtrip.repair_generated_model_roundtrips | console/tests/legacy_model_roundtrip_test.py::LegacyModelRoundtripTests |
| console.sentry.expected-not-found-errors | 过滤预期的资源不存在异常 | active | regression | goodrain_web.sentry_config.before_send | console/tests/sentry_config_test.py::test_before_send_drops_expected_not_found_exceptions<br>console/tests/sentry_config_test.py::test_before_send_keeps_server_side_service_and_region_errors |
| console.sentry.expected-region-frequent-error | 过滤预期的区域操作频繁异常 | active | regression | goodrain_web.sentry_config.before_send | console/tests/sentry_config_test.py::test_before_send_drops_region_api_frequent_operation_exception<br>console/tests/sentry_config_test.py::test_before_send_keeps_same_exception_name_from_other_modules |
| console.service-share.cnb-publish-command | 发布组件模板时清理 CNB 源码启动命令 | active | regression | console.services.share_services.ShareService.query_share_service_info | console/tests/service_share_test.py::ShareServiceCNBPublishCommandTestCase |
| console.service-share.create-record | 创建组件共享记录 | active | regression | console.views.service_share.ServiceShareRecordView.post | console/tests/service_share_test.py::ServiceShareRecordViewTestCase |
| console.service-share.create-snapshot-record | 创建基于快照的服务分享记录 | active | regression | console.views.service_share.ServiceShareRecordView.post | console/tests/service_share_test.py::ServiceShareRecordViewTestCase.test_post_snapshot_mode_uses_hidden_template_app_id |
| console.service-share.error-response | 服务分享异常时返回错误响应 | active | regression | console.views.service_share.ServiceShareRecordView.post | console/tests/service_share_test.py::ServiceShareRecordViewTestCase.test_post_returns_500_response_for_unexpected_exception |
| console.service-share.local-app-versions | 列出团队本地可分享应用版本 | active | regression | console.services.share_services.ShareService.get_team_local_apps_versions | console/tests/service_share_test.py::ShareServicePreferredAppTestCase.test_get_team_local_apps_versions_keeps_team_apps_when_preferred_app_is_hidden_snapshot |
| console.service-share.resolve-last-shared-app | 解析最近一次分享的应用版本 | active | regression | console.services.share_services.ShareService.get_last_shared_app_and_app_list | console/tests/service_share_test.py::ShareServicePreferredAppTestCase.test_get_last_shared_app_ignores_missing_versions_for_preferred_local_app |
| console.service-share.stopped-component-publish | 允许已停止组件发布 | active | regression | console.services.share_services.ShareService.check_service_source | console/tests/service_share_test.py::ShareServiceCheckServiceSourceTestCase |
| console.service-share.view-info | 查看组件共享详情 | active | regression | console.views.service_share.ServiceShareInfoView.get | console/tests/service_share_test.py::ServiceShareInfoViewTestCase |
| console.service-share.view-snapshot-info | 查看分享快照详情 | active | regression | console.views.service_share.ServiceShareInfoView.get | console/tests/service_share_test.py::ServiceShareInfoViewTestCase.test_get_returns_snapshot_template_payload |
| console.service-share.vm-qcow2-publish | 将虚拟机系统盘发布为 qcow2 镜像源 | active | regression | console.services.share_services.ShareService.sync_event | console/tests/service_share_test.py::ShareRepoVMServiceSourceTestCase.test_get_service_list_keeps_vm_run_components_for_publish<br>console/tests/service_share_test.py::ShareServiceCreateSnapshotPublishTestCase.test_sync_event_passes_vm_image_source_for_vm_publish<br>console/tests/service_share_test.py::ShareServiceCreateSnapshotPublishTestCase.test_sync_event_passes_vm_export_token_for_live_vm_publish<br>console/tests/service_share_test.py::ShareServiceVMPublishMetadataTestCase |
| console.service-share.vm-shutdown-guard | 虚拟机发布关机限制 | active | regression | console.services.share_services.ShareService.check_service_source | console/tests/service_share_test.py::ShareServiceCheckServiceSourceTestCase |
| console.source-code.optional-oauth-project-id | 允许 OAuth 仓库缺少项目 ID | active | regression | console.services.app.ConsoleAppService.init_repositories | console/tests/app_service_test.py::AppServiceTests.test_init_repositories_defaults_empty_oauth_project_id_to_zero |
| console.source-component.auto-create-flow | 执行源码组件自动创建全流程 | active | regression | console.services.source_component_service.auto_create_component | console/tests/source_component_service_test.py::SourceComponentServiceTests.test_auto_create_component_runs_full_source_flow |
| console.source-component.build-config-error | 应用默认源码构建配置失败时抛错 | active | regression | console.services.source_component_service.apply_default_build_config | console/tests/source_component_service_test.py::SourceComponentServiceTests.test_apply_default_build_config_raises_when_save_fails |
| console.source-component.check-failure | 源码组件检测失败时中止创建 | active | regression | console.services.source_component_service.auto_create_component | console/tests/source_component_service_test.py::SourceComponentServiceTests.test_auto_create_component_raises_on_check_failure |
| console.source-component.check-poll-failure | 源码组件检测失败时返回首个错误 | active | regression | console.services.source_component_service._wait_for_check_result | console/tests/source_component_service_test.py::SourceComponentServiceTests.test_wait_for_check_result_raises_with_first_error_info |
| console.source-component.check-poll-success | 源码组件检测轮询直到成功 | active | regression | console.services.source_component_service._wait_for_check_result | console/tests/source_component_service_test.py::SourceComponentServiceTests.test_wait_for_check_result_retries_until_success |
| console.source-component.check-request-failure | 源码组件检测请求失败时拦截创建 | active | regression | console.services.source_component_service.auto_create_component | console/tests/source_component_service_test.py::SourceComponentServiceTests.test_auto_create_component_rejects_check_request_failure |
| console.source-component.check-timeout-pending | Source Component Check Timeout Pending | active | regression | console.services.source_component_service | console/tests/source_component_service_test.py::SourceComponentServiceTests.test_auto_create_component_returns_pending_result_when_check_times_out |
| console.source-component.deploy-failure | 源码组件部署失败时拦截创建 | active | regression | console.services.source_component_service.auto_create_component | console/tests/source_component_service_test.py::SourceComponentServiceTests.test_auto_create_component_rejects_deploy_failure |
| console.source-component.detect-server-type | 识别源码仓库服务类型 | active | regression | console.services.source_component_service.infer_server_type | console/tests/source_component_service_test.py::SourceComponentServiceTests.test_infer_server_type_supports_git_svn_and_oss |
| console.source-component.duplicate-name-guard | 源码组件创建时拦截重复英文名 | active | regression | console.services.source_component_service.auto_create_component | console/tests/source_component_service_test.py::SourceComponentServiceTests.test_auto_create_component_rejects_duplicate_k8s_component_name |
| console.source-component.invalid-server-type | 拦截不支持的源码仓库服务类型 | active | regression | console.services.source_component_service.infer_server_type | console/tests/source_component_service_test.py::SourceComponentServiceTests.test_infer_server_type_rejects_unknown_server_type |
| console.source-component.maven-root-dockerfile-selection | Apply explicit root Dockerfile preference before Maven module branching | active | regression | SourceComponentService.auto_create_component | console/tests/source_maven_dockerfile_selection_test.py::MavenRootDockerfileSelectionTests |
| console.source-component.multi-service-guard | 单组件流程中拦截多组件源码检测结果 | active | regression | console.services.source_component_service.auto_create_component | console/tests/source_component_service_test.py::SourceComponentServiceTests.test_auto_create_component_rejects_multi_service_detection |
| console.source-component.normalize-code-source | 规范化源码来源类型 | active | regression | console.services.source_component_service.normalize_code_from | console/tests/source_component_service_test.py::SourceComponentServiceTests.test_normalize_code_from_maps_generic_git_to_gitlab_manual |
| console.source-component.normalize-code-version | 按来源类型规范化源码版本 | active | regression | console.services.source_component_service.normalize_code_version | console/tests/source_component_service_test.py::SourceComponentServiceTests.test_normalize_code_version_handles_tag_and_oss |
| console.source-component.normalize-git-url | 为 Git 地址追加一次子目录参数 | active | regression | console.services.source_component_service.normalize_git_url | console/tests/source_component_service_test.py::SourceComponentServiceTests.test_normalize_git_url_appends_subdirectory_once |
| console.source-component.prefer-dockerfile | Source Component Prefer Dockerfile | active | regression | console.services.source_component_service | console/tests/source_component_service_test.py::SourceComponentServiceTests.test_auto_create_component_prefers_dockerfile_when_requested |
| console.source-component.prefer-dockerfile-from-dockerfiles-flag | Source Component Prefer Dockerfile From Dockerfiles Flag | active | regression | console.services.source_component_service | console/tests/source_component_service_test.py::SourceComponentServiceTests.test_auto_create_component_prefers_dockerfile_when_dockerfiles_exist |
| console.team-application.workflow | 团队创建申请、审核和额度生效 | active | regression | console.services.team_applications.TeamApplicationService.review | console/tests/team_application_workflow_test.py::TeamApplicationWorkflowTest.test_isolated_lifecycle_and_http_contract |
| console.team-arch.empty-region-response | 区域架构响应为空时返回空列表 | active | regression | console.views.public_areas.TeamArchView.get | console/tests/team_overview_query_scope_test.py::TeamOverviewQueryScopeTest.test_team_arch_returns_empty_list_when_region_has_no_architectures |
| console.team-domain-monitor.time-range-validation | 校验域名监控时间范围 | active | regression | console.views.team.TeamSortDomainQueryView.get | console/tests/team_sort_domain_query_test.py::TeamSortDomainQueryTimeRangeTests |
| console.team-events.deleted-component-metadata | Preserve deleted component metadata in team events | active | regression | console.views.public_areas._enrich_service_events | console/tests/team_overview_query_scope_test.py::TeamOverviewQueryScopeTest.test_team_events_preserve_live_and_deleted_component_targets |
| console.team-query.current-user-membership | 仅列出当前用户已加入的团队 | active | regression | console.services.mcp_query_service.call_tool[rainbond_query_teams] | console/tests/mcp_query_service_test.py::MCPQueryServiceTeamQueryTests.test_query_teams_only_lists_teams_joined_by_current_user |
| console.team.create-invalid-namespace | 创建团队时拒绝非法命名空间 | active | regression | console.views.team.AddTeamView.post | console/tests/add_team_namespace_validation_test.py::AddTeamInvalidNamespaceTest.test_invalid_namespace_raises_qualified_name_error_not_typeerror |
| console.test-manifest.ignore-worktrees | 测试清单校验忽略嵌套 worktree 测试 | active | regression | scripts.validate_test_manifest.collect_marked_tests | scripts/validate_test_manifest_test.py::ValidateTestManifestTests |
| console.test-manifest.nonempty-marker-control | Unexpected empty marker scans fail closed | active | regression | scripts.validate_test_manifest.validate_manifest | scripts/validate_test_manifest_test.py::ManifestScanCompletenessTests |
| console.test-manifest.repo-relative-scan | Manifest scan ignores only repository internal excluded directories | active | regression | scripts.validate_test_manifest.collect_marked_tests | scripts/validate_test_manifest_test.py::ManifestRootBoundaryTests |
| console.tests.external-http-guard | 测试期间阻止外部 HTTP 请求 | active | regression | conftest._block_external_http_requests | console/tests/external_http_guard_test.py::ExternalHttpGuardTests |
| console.timeutil.current-date-str | 返回默认格式的当前日期字符串 | active | regression | console.utils.timeutil.current_time_to_str | console/tests/utils/timeutil_test.py::TimeUtilTests.test_current_time_to_str |
| console.timeutil.current-time | 返回当前 datetime 对象 | active | regression | console.utils.timeutil.current_time | console/tests/utils/timeutil_test.py::TimeUtilTests.test_current_time |
| console.timeutil.current-time-str | 返回格式化的当前时间字符串 | active | regression | console.utils.timeutil.current_time_str | console/tests/utils/timeutil_test.py::TimeUtilTests.test_current_time_str |
| console.timeutil.format | 将 datetime 对象格式化为指定字符串 | active | regression | console.utils.timeutil.time_to_str | console/tests/utils/timeutil_test.py::TimeUtilTests.test_time_to_str |
| console.timeutil.parse | 将格式化时间字符串解析为 datetime 对象 | active | regression | console.utils.timeutil.str_to_time | console/tests/utils/timeutil_test.py::TimeUtilTests.test_str_to_time |
| console.tool-visibility.enterprise-admin | 向企业管理员暴露管理工具集 | active | regression | console.services.mcp_query_service.list_tools[enterprise_admin] | console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_list_tools_for_enterprise_admin_includes_region_and_enterprise_tools |
| console.tool-visibility.standard-user | 向普通用户隐藏企业管理工具 | active | regression | console.services.mcp_query_service.list_tools[standard_user] | console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_list_tools_for_non_enterprise_admin_hides_region_and_enterprise_tools |
| console.topology.batch-status-error-logging | 拓扑批量状态失败仅记录一次真实异常 | active | regression | console.services.topological_services.TopologicalService.get_group_topological_graph | console/tests/app_component_performance_test.py::TopologicalServicePerformanceTests.test_topology_logs_batch_status_failure_once_with_exception_context |
| console.topology.polling-lifecycle | 拓扑单链轮询及源码一致的实际 iframe 产物 | active | regression | weavescope-topolog.web-api-utils.getNodesDelta | www/static/www/weavescope-topolog-src/app/scripts/utils/topology-polling.node.test.js<br>www/static/www/weavescope-topolog-src/scripts/polling-asset.node.test.cjs |
| console.upgrade.completed-record-summary | 恢复浏览器进度时核对已完成的升级记录 | active | regression | GET /console/update/record | console/tests/sqlite_upgrade_safety_test.py |
| console.upgrade.enterprise-access | Restrict platform upgrade and status to enterprise administrators and owned regions | active | regression | UpgradeAdminView.initial; UpgradeView.post/get | console/tests/upgrade_result_test.py::UpgradeEnterpriseAccessTests |
| console.upgrade.internal-version-feed | Allow explicit internal version feed when cloud marketplace is disabled | active | regression | console.views.upgrade.fetch_json_data | console/tests/upgrade_result_test.py::UpgradeInternalFeedTests |
| console.upgrade.region-protocol | Preserve partial region upgrade receipts and forward explicit status targets | active | regression | RegionInvokeApi.upgrade_region/list_upgrade_status | console/tests/upgrade_result_test.py::UpgradeRegionProtocolTests |
| console.upgrade.region-target-planning | Observe every region before planning optional UI omission and submitting online upgrades | active | integration | GET /console/update?planning=true; POST /console/update; regional upgrade status | console/tests/online_upgrade_plan_test.py::OnlineUpgradePlanningTests |
| console.upgrade.result-propagation | 跨区域聚合在线升级失败且不误报滚动完成 | active | regression | POST /console/update; GET /console/update/regions/<region_name>/status | console/tests/upgrade_result_test.py::UpgradeResultTests |
| console.upgrade.retry-failed-scope-safety | Restrict failed-region retry scope to evidenced failures and preserve task rollback history | active | regression | console.services.online_upgrade_plan.resolve_retry_failed_regions | console/tests/sqlite_upgrade_safety_test.py::RetryFailedScopeSafetyTests::test_classify_live_status_separates_failed_upgrading_completed_and_unknown<br>console/tests/sqlite_upgrade_safety_test.py::RetryFailedScopeSafetyTests::test_resolve_retry_scope_handles_transient_timeout_empty_list_upgrading_and_new_clusters<br>console/tests/sqlite_upgrade_safety_test.py::RetryFailedScopeSafetyTests::test_retry_claim_submission_validates_task_change_and_preserves_rollback_history |
| console.upgrade.retry-failed-view-scope | Prevent UpgradeView failed-region retry from resubmitting completed, upgrading, unknown, or new clusters | active | regression | POST /console/update?retry_failed_only=true | console/tests/online_upgrade_plan_test.py::OnlineUpgradePlanningTests::test_retry_failed_only_view_never_resubmits_completed_upgrading_unknown_or_new_cluster |
| console.upgrade.transport-outcomes | 真实HTTP解码与企业权限链保留升级预检及输入错误 | active | integration | RegionInvokeApi.upgrade_region -> UpgradeView.post/get/dispatch | console/tests/upgrade_transport_test.py::UpgradeTransportOutcomeTests<br>console/tests/upgrade_transport_test.py::UpgradeDispatchAccessTests |
| console.url.path-legal | 校验路径是否满足 URL 路径合法性规则 | active | regression | console.utils.urlutil.is_path_legal | console/tests/utils/urlutil_test.py::UrlUtilTests.test_is_path_legal |
| console.url.query-build | 根据基础路径和参数构建 GET URL | active | regression | console.utils.urlutil.set_get_url | console/tests/utils/urlutil_test.py::UrlUtilTests.test_set_get_url |
| console.url.query-empty | 即使没有查询参数也能构建 GET URL | active | regression | console.utils.urlutil.set_get_url | console/tests/utils/urlutil_test.py::UrlUtilTests.test_set_get_url_with_empty_params |
| console.user-details.batch-team-region-reads | 批量读取当前用户授权团队区域 | active | regression | console.views.user_operation.UserDetailsView.get | console/tests/user_details_region_batch_test.py::UserDetailsRegionBatchIntegrationTests<br>console/tests/user_details_region_batch_test.py::UserDetailsRegionBatchViewTests |
| console.user-registration.required-username | 注册缺少用户名时返回表单错误 | active | regression | console.views.user_operation.TenantServiceView.post | console/tests/user_registration_view_test.py::TenantServiceRegistrationViewTests.test_post_preserves_numeric_username_before_form_validation<br>console/tests/user_registration_view_test.py::TenantServiceRegistrationViewTests.test_post_returns_form_error_when_username_is_missing |
| console.user.access-key-expiry-bounds | 生成访问令牌前校验有效期范围 | active | regression | console.services.user_accesstoken_services.UserAccessTokenServices.create_user_access_key | console/tests/user_accesstoken_expiry_test.py::UserAccessTokenExpiryTests |
| console.user.access-token-delete-log | 删除访问令牌时记录令牌备注 | active | regression | console.views.user_accesstoken.UserAccessTokenRUDView.delete | console/tests/user_accesstoken_delete_log_test.py::UserAccessTokenDeleteLogTest.test_delete_logs_token_note_without_nameerror |
| console.user.current-profile | 查看当前用户身份信息 | active | regression | console.services.mcp_query_service.get_current_user | console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_get_current_user_returns_identity_and_enterprise_admin_flag |
| console.user.favorite-delete-log | 删除收藏视图时记录收藏名称 | active | regression | console.views.user_operation.UserFavoriteUDView.delete | console/tests/user_favorite_delete_log_test.py::UserFavoriteDeleteLogTest |
| console.user.get-users-by-ids | 通过用户仓储按用户 ID 列表批量查询用户 | active | regression | console.services.user_services.UserService.get_users_by_user_ids | console/tests/user_services_get_by_ids_test.py::GetUsersByUserIdsTest.test_delegates_to_repo_get_by_user_ids |
| console.user.password-reset-invalid-link | Reject invalid password reset links without server errors | active | regression | POST /console/users/begin_password_reset | console/tests/password_reset_view_test.py::PasswordResetViewTestCase |
| console.users.delete-with-team-transfer | 删除用户时批量交接团队所有权 | active | integration | console.services.user_deletion.UserDeletionService.delete | console/tests/user_deletion_transfer_test.py::UserDeletionTransferTests |
| console.users.numeric-username | Numeric username creation and unambiguous login | active | regression | console.services.user_identity | console/tests/numeric_username_test.py::NumericUsernameTests |
| console.validation.display-name | 校验用户展示名称的中英文数字与连接符规则 | active | regression | console.utils.validation.validate_name | console/tests/utils/validation_test.py::NamespaceNormalizationTests.test_validate_name |
| console.validation.k8s-qualified-name | 校验 Kubernetes 合法资源名称格式 | active | regression | console.utils.validation.is_qualified_name | console/tests/utils/validation_test.py::NamespaceNormalizationTests.test_is_qualified_name |
| console.version.compare | 比较语义化风格的版本字符串 | active | regression | console.utils.version.compare_version | console/tests/utils/version_test.py::VersionUtilsTests.test_compare_version |
| console.version.newer-filter | 筛选出高于当前版本的新版本 | active | regression | console.utils.version.get_new_versions | console/tests/utils/version_test.py::VersionUtilsTests.test_get_new_versions |
| console.version.sort-desc | 按降序排列版本字符串 | active | regression | console.utils.version.sorted_versions | console/tests/utils/version_test.py::VersionUtilsTests.test_sorted_versions |
| console.virtual-machine.platform-runtime-guard | 虚拟机平台运行状态校验委托到平台插件守卫 | active | regression | console.services.virtual_machine.VirtualMachineService.ensure_vm_platform_running | console/tests/vm_create_flow_regression_test.py::VMCreateFlowRegressionTests.test_ensure_vm_platform_running_delegates_to_platform_plugin_guard |
| console.virtual-machine.registry-root-disk | 使用 registry 导入的系统盘创建虚拟机 | active | regression | console.services.virtual_machine.VirtualMachineService.create_vm | console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests |
| console.vm-asset.delete-active-reference-guard | 仅当活跃虚拟机仍引用时阻止删除镜像资产 | active | regression | console.services.virtual_machine.VirtualMachineService.delete_vm_image | console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_delete_vm_image_ignores_orphan_vm_asset_attrs<br>console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_delete_vm_image_blocks_active_vm_asset_reference<br>console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_delete_vm_image_ignores_incomplete_vm_service_reference |
| console.vm-asset.delete-internal-registry-manifest | Delete internal VM registry manifest before removing local VM asset | active | regression | console.services.virtual_machine.VirtualMachineService.delete_vm_image | console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_delete_vm_image_deletes_unique_internal_registry_manifest<br>console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_delete_vm_image_skips_registry_manifest_when_image_url_is_shared<br>console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_delete_vm_image_skips_registry_manifest_for_external_registry_asset |
| console.vm-asset.incomplete-service-cleanup-preserves-ready-assets | 删除未完成虚拟机组件时保留已就绪镜像资产 | active | regression | console.services.app_actions.app_manage.AppManageService._truncate_service | console/tests/app_manage_test.py::AppManageIncompleteVMCleanupTests.test_truncate_service_keeps_ready_uploaded_vm_asset |
| console.vm-asset.reference-components | 虚拟机镜像资产引用组件列表 | active | regression | console.services.virtual_machine.VirtualMachineService.serialize_vm_image | console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_get_vm_asset_includes_explicit_reference_components<br>console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_get_vm_asset_includes_legacy_image_reference_components |
| console.vm-batch-power.preserve-disks | Route VM batch power through single-component lifecycle APIs | active | regression | console.services.app_actions.app_manage.AppManageService.batch_operations | console/tests/app_manage_test.py::VMBatchPowerSafetyTests |
| console.vm-capabilities.persistent-storage-options | VM创建能力响应返回真实持久化存储选项 | active | regression | console.views.app_config.app_domain.VirtualMachineCapabilityView.get | console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_vm_persistent_storage_options_share_service_options_and_filter_unavailable_types<br>console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_vm_storage_options_keep_saas_provider_override<br>console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_vm_persistent_storage_options_accept_dict_and_reject_malformed_region_responses<br>console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_vm_capabilities_include_persistent_storage_options_and_failure_is_not_success |
| console.vm-create.port-operator | VM SSH port uses a string operator when the display name is absent | active | regression | console.views.app_create.vm_run.VMRunCreateView.post | console/tests/vm_example_password_login_test.py::VMExamplePasswordLoginTests.test_missing_display_name_keeps_ssh_port_operator_a_string |
| console.vm-example.password-login-bootstrap | Ubuntu VM 示例登录初始化与凭据脱敏 | active | regression | console.views.app_create.vm_run.VMRunCreateView.post | console/tests/vm_example_password_login_test.py::VMExamplePasswordLoginTests |
| console.vm-guest.profile-observation | 虚拟机来宾状态与配置视图保持真实观测 | active | regression | console.services.virtual_machine.VirtualMachineService.get_vm_profile | console/tests/vm_guest_status_test.py::VMGuestStatusNormalizationTests<br>console/tests/vm_profile_runtime_status_test.py::VMGuestStatusIntegrationTests |
| console.vm-images.single-conversion-import | 七类磁盘保留源格式并经专属构建制品交CDI单次导入 | active | regression | VMRunCreateView -> Builder artifact binding -> build_vm_create_disk_imports | console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_builder_runtime_asset_preserves_plain_disk_source_formats<br>console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_plain_disk_formats_are_inferred_and_single_file_wrappers_rejected<br>console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_single_file_data_disk_requires_owned_publication_and_keeps_source_format<br>console/tests/vm_asset_instantiation_test.py::VMAssetInstantiationTests.test_single_file_disk_assets_cannot_claim_ready_or_disguise_format<br>console/tests/vm_asset_instantiation_test.py::VMAssetInstantiationTests.test_new_disk_asset_metadata_cannot_disguise_validation_as_qcow2<br>console/tests/vm_asset_instantiation_test.py::VMAssetInstantiationTests.test_new_plain_disk_requests_use_owned_build_output_and_keep_legacy_media_paths<br>console/tests/vm_asset_instantiation_test.py::VMAssetInstantiationTests.test_vmdk_url_upload_and_ready_asset_keep_source_metadata_and_registry_runtime |
| console.vm-images.vmdk-runtime-root | 导入已校验发布的VMDK镜像并兼容旧QCOW2制品 | active | regression | VirtualMachineService.build_vm_create_disk_imports | console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_vmdk_root_uses_validated_registry_artifact_and_never_installer_layout<br>console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_legacy_converted_vmdk_root_keeps_qcow2_without_new_build |
| console.vm-images.vmdk-source-format | Normalize VMDK source metadata across asset ingestion and URL paths | active | regression | VirtualMachineService.normalize_vm_source_format | console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_vmdk_source_inference_uses_url_path_and_preserves_compression<br>console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_vmdk_asset_metadata_is_normalized_and_unknown_format_rejected |
| console.vm-jobs.durable-observation | Persist VM task request and reconcile Region evidence across restart | active | integration | console.services.vm_restore_worker.VMJobRunner | console/tests/vm_job_runtime_test.py<br>console/tests/vm_job_process_restart_test.py |
| console.vm-jobs.scoped-status | Report scoped durable task status and unavailable write capabilities | active | integration | GET /console/teams/{team}/apps/{alias}/vm-jobs/{operation} | console/tests/vm_job_views_test.py |
| console.vm-jobs.supervised-runtime | 仅安装虚拟机插件后启动任务并隔离任务故障 | active | integration | console.vm_job_supervisor.supervise | console/tests/vm_job_supervisor_test.py<br>console/tests/vm_job_health_test.py<br>console/tests/vm_job_activation_test.py |
| console.vm-overview.vnc-url-plugin-fallback | 在缺少查询参数时从插件回填虚拟机概览 VNC 地址 | active | regression | console.views.app_overview.AppDetailView.get | console/tests/vm_detail_view_test.py::AppVMDetailViewTests.test_get_builds_vm_vnc_url_from_plugin_fallback_when_query_param_missing |
| console.vm-profile.template-root-disk-fallback | VM profile falls back to template root disk metadata | active | regression | console.services.virtual_machine.VirtualMachineService.get_vm_profile | console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_get_vm_profile_falls_back_to_template_root_disk_metadata_when_asset_missing |
| console.vm-restore.attribute-transfer | VM restore private attribute transfer boundary | active | regression | console.services.vm_login_security.filter_vm_login_transfer_attributes | console/tests/vm_restore_attribute_transfer_test.py::VMRestoreAttributeTransferTestCase<br>console/tests/vm_restore_attribute_transfer_test.py::VMRestoreStoredTemplateTransferTestCase<br>console/tests/vm_restore_attribute_transfer_test.py::VMRestorePublicVersionComparisonTestCase |
| console.vm-restore.command-journal | 恢复命令持久意图与观察 | active | regression | console.services.vm_restore_journal.VMRestoreJournal.issue_restore_command | console/tests/vm_restore_command_journal_test.py::VMRestoreCommandJournalTests |
| console.vm-restore.command-process-restart | 恢复命令硬退出与进程续作 | active | integration | console.services.vm_restore_worker.VMJobRunner.process | console/tests/vm_restore_command_process_restart_test.py::VMRestoreCommandProcessRestartTests |
| console.vm-restore.command-worker | 恢复 Worker 真实 SDK 命令对账 | active | integration | console.services.vm_restore_command_worker.RestoreCommandRunner.process | console/tests/vm_restore_command_worker_test.py::VMRestoreCommandWorkerTests |
| console.vm-restore.config-seals-v11 | 固定 Go v1.1 配置哈希与电源封存 | active | integration | console.services.vm_restore_journal.restore_observation | console/tests/vm_restore_config_v11_test.py::VMRestoreConfigV11Tests |
| console.vm-restore.journal | Internal durable VM restore journal | active | integration | console.services.vm_restore_journal.VMRestoreJournal | console/tests/vm_restore_journal_test.py::VMRestoreJournalTestCase |
| console.vm-restore.journal-integrity | 原请求不可变与本地源绑定单调日志 | active | integration | console.services.vm_restore_journal.VMRestoreJournal.record_restore_status | console/tests/vm_journal_integrity_repair_test.py::VMJournalIntegrityRepairTests |
| console.vm-restore.native-http | Proxy scoped native VM snapshot restores | active | integration | console.views.vm_snapshot.VMSnapshotRestoreView | console/tests/vm_snapshot_read_api_test.py::VMSnapshotReadAPITestCase.test_native_restore_start_and_status_keep_scoped_region_contract<br>console/tests/vm_snapshot_read_api_test.py::VMSnapshotReadAPITestCase.test_native_restore_rejects_unscoped_or_invalid_requests_before_region<br>console/tests/vm_snapshot_read_api_test.py::VMSnapshotReadAPITestCase.test_native_restore_advance_contract_is_optional_strict_and_readonly<br>console/tests/vm_snapshot_read_api_test.py::VMSnapshotReadAPITestCase.test_native_restore_configuration_changed_is_safe_nonretryable_and_bilingual |
| console.vm-restore.pending-read-floor | 读取续作前验证持久 pending 请求下界 | active | regression | console.services.vm_restore_journal.restore_rpc_state | console/tests/vm_journal_pending_floor_test.py::PendingReadFloorTests |
| console.vm-restore.private-attributes | VM restore private attribute public boundary | active | regression | console.services.k8s_attribute.ComponentK8sAttributeService | console/tests/vm_restore_private_attributes_test.py::VMRestorePrivateAttributesTestCase |
| console.vm-restore.region-rpc-v1 | 虚拟机恢复作用域有界RPC | active | integration | www.apiclient.regionapi.RegionInvokeApi.command_vm_restore | console/tests/vm_restore_rpc_test.py::VMRestoreRPCSDKTests |
| console.vm-root-disk-selected-storage-type | update_check_app 为新建虚拟机根盘使用所选存储类型 | active | regression | console.services.app.AppService.update_check_app | console/tests/vm_live_migration_storage_test.py::VMLiveMigrationStorageTests.test_update_check_app_uses_selected_storage_type_for_new_vm_root_disk |
| console.vm-run.new-asset-image-name-validation | 校验新建虚拟机镜像资产名称 | active | regression | console.views.app_create.vm_run.VMRunCreateView.post | console/tests/vm_asset_instantiation_test.py::VMAssetInstantiationTests.test_vm_run_rejects_invalid_image_name_before_new_asset_or_component_creation<br>console/tests/vm_asset_instantiation_test.py::VMAssetInstantiationTests.test_vm_run_rejects_non_string_image_name_and_import_sources<br>console/tests/vm_asset_instantiation_test.py::VMAssetInstantiationTests.test_vm_runtime_image_name_validator_enforces_oci_tag_boundaries |
| console.vm-run.plain-builder-runtime | New plain disk requests consume owned Builder runtime outputs | active | regression | POST /console/teams/{tenant}/apps/vm_run | console/tests/vm_asset_instantiation_test.py::VMAssetInstantiationTests.test_new_plain_disk_requests_use_owned_build_output_and_keep_legacy_media_paths |
| console.vm-run.platform-runtime-guard | 虚拟机平台异常时禁止创建虚拟机组件 | active | regression | console.views.app_create.vm_run.VMRunCreateView.post | console/tests/vm_asset_instantiation_test.py::VMAssetInstantiationTests.test_vm_run_create_rejects_when_vm_plugin_not_running |
| console.vm-run.reject-root-ssh-bootstrap | 创建虚拟机前拒绝 root SSH 初始化 | active | regression | POST /console/teams/{team}/apps/vm_run | console/tests/vm_asset_instantiation_test.py::VMAssetInstantiationTests.test_vm_ssh_bootstrap_rejects_root_with_non_root_username_hint<br>console/tests/vm_asset_instantiation_test.py::VMAssetInstantiationTests.test_vm_run_rejects_root_ssh_before_any_creation |
| console.vm-run.source-input-boundary | Reject ambiguous and unsafe VM URL and upload sources before side effects | active | regression | POST /console/teams/{tenant}/apps/vm_run | console/tests/vm_asset_instantiation_test.py::VMAssetInstantiationTests.test_vm_run_sources_are_unambiguous_and_scoped_before_side_effects<br>console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_vmdk_asset_metadata_is_normalized_and_unknown_format_rejected |
| console.vm-run.ssh-public-key-bootstrap | 校验 Linux 虚拟机 SSH 初始化并登记内网端口 | active | regression | console.views.app_create.vm_run.VMRunCreateView.post | console/tests/vm_asset_instantiation_test.py::VMAssetInstantiationTests.test_vm_ssh_bootstrap_accepts_only_linux_disk_images<br>console/tests/vm_asset_instantiation_test.py::VMAssetInstantiationTests.test_vm_run_rejects_invalid_ssh_before_creating_asset_or_component<br>console/tests/vm_asset_instantiation_test.py::VMAssetInstantiationTests.test_vm_run_records_linux_ssh_runtime_and_internal_port_before_returning<br>console/tests/vm_asset_instantiation_test.py::VMAssetInstantiationTests.test_vm_run_rolls_back_asset_component_attrs_group_and_port_when_ssh_port_fails<br>console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_build_vm_runtime_attrs_maps_ssh_inputs_and_preserves_uefi_firmware_mode<br>console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_create_region_service_includes_ssh_attrs_and_internal_port_without_exposing_key_in_profile |
| console.vm-run.vmdk-source | Create VMDK VM sources with explicit format and bootstrap trust boundaries | active | regression | POST /console/teams/{tenant}/apps/vm_run | console/tests/vm_asset_instantiation_test.py::VMAssetInstantiationTests.test_vmdk_url_upload_and_ready_asset_keep_source_metadata_and_registry_runtime<br>console/tests/vm_asset_instantiation_test.py::VMAssetInstantiationTests.test_vm_run_explicit_source_format_rejects_unknown_before_side_effects<br>console/tests/vm_asset_instantiation_test.py::VMAssetInstantiationTests.test_vmdk_source_does_not_gain_ssh_or_noble_password_bootstrap_trust |
| console.vm-snapshot.capacity-evidence | Compare logical Region capacity without rewriting physical snapshot bytes | active | regression | SnapshotJobRunner -> SnapshotCapacityEvidence -> SnapshotManifestService | console/tests/vm_snapshot_capacity_test.py::SnapshotCapacityTests<br>console/tests/vm_snapshot_jobs_worker_test.py::SnapshotJobsWorkerTests |
| console.vm-snapshot.durable-worker | 普通快照持久任务入队与唯一后台执行闭环 | active | integration | console.services.vm_snapshot_jobs.SnapshotJobService.submit -> VMJobRunner default snapshot factory | console/tests/vm_snapshot_jobs_worker_test.py |
| console.vm-snapshot.enqueue-api | Scoped durable snapshot HTTP enqueue and canonical status | active | integration | POST /console/teams/{team}/apps/{alias}/vm-snapshots -> SQL job; GET /vm-jobs/{operation_id} | console/tests/vm_snapshot_enqueue_api_test.py |
| console.vm-snapshot.existing-capability | 当前虚拟机完整盘集合快照能力读取 | active | integration | GET /console/teams/{team}/apps/{alias}/vm-snapshot-capability | console/tests/vm_existing_snapshot_capability_test.py::ExistingVMSnapshotCapabilityTests |
| console.vm-snapshot.explicit-retry | Discover active snapshot jobs and explicitly retry the original immutable request | active | integration | GET /vm-jobs/active; POST /vm-jobs/{operation_id}/retry | console/tests/vm_snapshot_enqueue_api_test.py::SnapshotEnqueueAPITests<br>console/tests/vm_snapshot_jobs_worker_test.py::SnapshotJobsWorkerTests |
| console.vm-snapshot.manifest-ack-helper | 普通虚拟机快照manifest提交后ACK构造与证据拒绝 | active | integration | console.services.vm_snapshot_manifest_ack.SnapshotManifestService | console/tests/vm_snapshot_manifest_ack_test.py |
| console.vm-snapshot.private-control-boundary | Private VM journal public boundary and original exposure controls | active | regression | public attribute service/repository and isolated SQL internal journal | console/tests/vm_snapshot_private_boundary_test.py |
| console.vm-snapshot.read-api | 在实际Main源码上按组件权限读取快照 | active | integration | GET /console/teams/{tenantName}/apps/{serviceAlias}/vm-snapshots[/{snapshot_name}] | console/tests/vm_snapshot_read_api_test.py::VMSnapshotReadAPITestCase |
| console.vm-snapshot.region-client | 虚拟机快照 Region 调用与受理状态契约 | active | regression | www.apiclient.regionapi.RegionInvokeApi.prepare_vm_snapshot | console/tests/vm_snapshot_region_client_test.py::VMSnapshotRegionClientTestCase |
| console.vm-snapshot.region-client-path-validation | 传输前拒绝非法虚拟机快照路径 | active | regression | RegionInvokeApi snapshot request path validation | console/tests/vm_snapshot_region_client_path_test.py::VMSnapshotRegionClientPathTestCase |
| console.vm-snapshot.sdk-hooks | Bounded snapshot SDK raw status and private transport | active | integration | RegionInvokeApi snapshot methods | console/tests/vm_snapshot_create_api_test.py |
| console.vm-source.raw-format-inference | 正确识别原始及压缩虚拟机镜像格式 | active | regression | VirtualMachineService._infer_asset_format | console/tests/virtual_machine_service_test.py::VMImageFormatInferenceTests |
| console.vm-storage-any-access-mode | 允许虚拟机使用任意访问模式的存储 | active | regression | console.services.app_config.volume_service.AppVolumeService.build_vm_live_migration_volume_settings | console/tests/vm_live_migration_storage_test.py::VMLiveMigrationStorageTests |
| console.vm-storage.managed-snapshot-projection | Strict managed snapshot storage eligibility projection | active | regression | AppVolumeService.get_vm_persistent_storage_options -> project_creation_storage_option | console/tests/vm_managed_storage_projection_test.py |
| console.vm-storage.snapshot-capability | 虚拟机存储快照能力透传 | active | regression | console.services.app_config.volume_service.AppVolumeService.get_vm_persistent_storage_options | console/tests/vm_storage_snapshot_capability_test.py::VMStorageSnapshotCapabilityTestCase |
| console.vm-template-import.delete-abnormal-vm | delete 允许异常状态虚拟机跳过运行中校验 | active | regression | console.services.app_actions.app_manage.AppManageService.delete | console/tests/app_manage_test.py::AppManageVMRestoreDeleteTests.test_delete_allows_abnormal_vm_to_skip_running_guard |
| console.vm-template-import.delete-restoring-vm | Allow deleting restoring VM components | active | regression | console.services.app_actions.app_manage.AppManageService.delete | console/tests/app_manage_test.py::AppManageVMRestoreDeleteTests |
| console.vm-template-import.restore-operation-record | VM template import restore operation record exposes progress | active | unit | console.services.app_actions.app_log.AppEventService.build_vm_restore_event | console/tests/vm_profile_runtime_status_test.py::VMRestoreEventTests.test_build_vm_restore_event_exposes_progress_and_importer_logs<br>console/tests/vm_profile_runtime_status_test.py::VMRestoreEventTests.test_build_vm_restore_event_marks_success_after_import_finishes |
| console.vm-template.legacy-republish-initialization-isolation | 旧快照再公开发布时剥离虚拟机初始化凭据 | active | regression | ShareService._build_publish_template_from_snapshot | console/tests/vm_example_password_login_test.py::VMExamplePasswordLoginTests.test_legacy_snapshot_republish_strips_initialization_without_mutating_private_source |
| console.vm-template.login-initialization-isolation | 公开模板剥离初始化凭据并保留私有恢复 | active | regression | Public template export/import versus private VM restore and Region sync | console/tests/vm_example_password_login_test.py::VMExamplePasswordLoginTests.test_public_share_and_legacy_template_import_remove_all_login_initialization<br>console/tests/vm_example_password_login_test.py::VMExamplePasswordLoginTests.test_internal_region_sync_preserves_owned_password_initialization<br>console/tests/vm_example_password_login_test.py::VMExamplePasswordLoginTests.test_template_upgrade_ignores_old_ssh_pair_without_replacing_owner_pair<br>console/tests/vm_example_password_login_test.py::VMExamplePasswordLoginTests.test_transfer_helper_drops_partial_pairs_and_empty_legacy_fields_without_mutation<br>console/tests/vm_example_password_login_test.py::VMExamplePasswordLoginTests.test_owner_generic_api_still_reads_ssh_username_and_public_key<br>console/tests/vm_example_password_login_test.py::VMExamplePasswordLoginTests.test_private_group_backup_keeps_hash_for_vm_restore |
| console.vm-template.private-rollback-initialization | 同虚拟机私有快照回退保留 SSH 初始化 | active | regression | Private snapshot reconstruction and failed-upgrade Region rollback | console/tests/vm_example_password_login_test.py::VMExamplePasswordLoginTests.test_private_snapshot_and_failed_upgrade_rollback_keep_owner_ssh_pair |
| console.vm-vnc.scoped-proxy | Authorize same-origin component-scoped VNC HTTP and binary WebSocket access | active | regression | ComponentVNCView and AppVMProfileView | console/tests/vm_vnc_proxy_test.py::VMVNCProxyTests<br>console/tests/vm_detail_view_test.py::ScopedVNCDetailContractTests |
| console.vm.bulk-build-source | 批量虚拟机构建保留镜像源 | active | regression | console.services.app_actions.app_manage.AppManageService.deploy_services_info | console/tests/app_manage_test.py::AppManageBulkVMBuildTests |
| console.vm.disk-expansion-runtime-projection | 在虚拟机磁盘布局中保留 PVC 扩容观察字段 | active | regression | console.services.virtual_machine.VirtualMachineService._build_vm_volume_disk_items | console/tests/vm_disk_expansion_projection_test.py::VMDiskExpansionProjectionTests |
| console.volume.exact-integer-mode | Volume mode preserves exact integer policy | active | regression | console.views.app_config.app_volume.ensure_volume_mode | console/tests/quality_gate_regression_test.py::ExactVolumeModeTests |
| console.webhook.custom-deploy-missing-component | 自定义部署回调在组件已删除时返回 404 | active | regression | console.views.webhook.CustomWebHooksDeploy.post | console/tests/custom_webhook_test.py::CustomWebhookDeployTests.test_post_returns_not_found_before_reading_key_for_deleted_component<br>console/tests/custom_webhook_test.py::CustomWebhookDeployTests.test_post_still_rejects_invalid_key_for_existing_component |
| openapi.app-service.team-not-found | 应用关联的团队不存在时返回404错误 | active | regression | openapi.services.app_service.AppService.get_app_services_and_status | console/tests/openapi_app_service_team_not_found_test.py::AppServiceTeamNotFoundTest |
| openapi.app.create-third-component-deploy-key | OpenAPI 创建第三方 api 组件时生成密钥 | active | regression | openapi.views.apps.apps.CreateThirdComponentView.post | console/tests/openapi_third_component_deploy_repo_test.py::ThirdComponentDeployRepoTest.test_deploy_repo_is_the_singleton_not_the_module |
| openapi.app.team-apps-close | OpenAPI 关闭团队全部应用 | active | regression | openapi.views.apps.apps.TeamAppsCloseView.post | console/tests/openapi_team_apps_close_test.py::TeamAppsCloseTest.test_post_unpacks_three_return_values_from_batch_action |
| openapi.base.team-not-initialized-in-region | 团队未在该集群中初始化时返回409错误 | active | regression | openapi.views.base.TeamAPIView.initial | console/tests/openapi_base_team_region_init_test.py::TeamAPIViewRegionInitTest |
| openapi.enterprise.service-overview | OpenAPI 企业组件状态总览 | active | regression | openapi.views.enterprise_view.ServiceOverview.get | console/tests/openapi_service_overview_import_test.py::ServiceOverviewImportTest.test_service_overview_singleton_is_resolvable |
| openapi.service-config.domain-set-headers-service-default | HTTP 策略高级配置服务层默认缺失 set_headers | active | regression | console.services.app_config.domain_service.DomainService.update_http_rule_config | console/tests/openapi_service_config_validation_test.py::OpenAPIServiceConfigValidationTest.test_http_rule_config_defaults_missing_set_headers_in_service |
| openapi.service-config.env-note-optional | OpenAPI 组件环境变量备注可省略 | active | regression | console.services.app_config.env_service.AppEnvVarService.update_or_create_envs | console/tests/openapi_service_config_validation_test.py::OpenAPIServiceConfigValidationTest.test_update_or_create_envs_defaults_missing_note |
| openapi.service-config.http-set-headers-optional | OpenAPI HTTP 网关 set_headers 可省略 | active | regression | openapi.serializer.gateway_serializer.HTTPConfiguration | console/tests/openapi_service_config_validation_test.py::OpenAPIServiceConfigValidationTest.test_http_configuration_defaults_missing_set_headers |
| openapi.service-config.port-alias-blank | OpenAPI 组件端口别名可留空自动生成 | active | regression | openapi.serializer.app_serializer.ComponentPortReqSerializers | console/tests/openapi_service_config_validation_test.py::OpenAPIServiceConfigValidationTest.test_component_port_serializer_allows_blank_alias_for_auto_generation |
| openapi.service-config.port-open-outer-app-context | OpenAPI 开启组件外部端口时解析应用上下文 | active | regression | console.services.app_config.port_service.AppPortService.manage_port | console/tests/openapi_service_config_validation_test.py::OpenAPIServiceConfigValidationTest.test_manage_port_resolves_app_when_opening_outer_port |
| openapi.service-config.validation-error-shape | OpenAPI 参数校验错误不返回 traceback | active | regression | console.views.base.custom_exception_handler | console/tests/openapi_service_config_validation_test.py::OpenAPIServiceConfigValidationTest.test_validation_error_response_does_not_expose_traceback |
| openapi.team.delete-error-propagation | OpenAPI 删除团队时正确透出业务异常 | active | regression | openapi.views.team_view.TeamInfo.delete | console/tests/openapi_team_delete_except_test.py::TeamDeleteExceptTest.test_service_error_propagates_instead_of_typeerror |
| rainbond-console.cnb-runtime.default-consistency | 读取保存及构建提交保持自动版本来源 | active | regression | CNB check/create/build env and build submission | console/tests/cnb_default_consistency_test.py<br>console/tests/cnb_default_entrypoints_test.py |
| rainbond-console.delivery.vm-boot-hardware | 交付模板安装及磁盘编辑时保留捕获系统盘控制器 | active | regression | console.services.vm_delivery_preparation.captured_component | console/tests/vm_delivery_boot_metadata_test.py::VMDeliveryBootMetadataTest<br>console/tests/vm_delivery_preparation_test.py::VMDeliveryPreparationRegressionTest |
| rainbond-console.delivery.vm-current-disk-preparation | VM delivery preparation freezes capture artifacts and preserves container delivery | active | integration | console.services.vm_delivery_preparation.VMDeliveryPreparation | console/tests/vm_delivery_preparation_test.py::VMDeliveryPreparationRegressionTest.test_vm_delivery_lifecycle<br>console/tests/vm_delivery_preparation_test.py::VMDeliveryPreparationRegressionTest.test_preparation_view_requires_application_write_scope_and_returns_a_task<br>console/tests/vm_delivery_preparation_test.py::VMDeliveryPreparationRegressionTest.test_region_capture_client_matches_scoped_methods_and_bounded_timeouts<br>console/tests/vm_delivery_preparation_test.py::VMDeliveryPreparationRegressionTest.test_gateway_supports_default_region_and_configured_delivery_registries |
| rainbond-console.vm-disks.container-disk-cdrom | VM disk layout accepts container disk CD-ROM media | active | regression | console.services.virtual_machine.VirtualMachineService.validate_vm_disk_layout | console/tests/vm_create_flow_regression_test.py::VMCreateFlowRegressionUnitTests.test_validate_vm_disk_layout_accepts_container_disk_cdrom<br>console/tests/vm_create_flow_regression_test.py::VMCreateFlowRegressionUnitTests.test_validate_vm_disk_layout_rejects_container_disk_without_image |
| rainbond-console.vm-disks.iso-installer-compat | 当 VM 运行时提示不完整时仍为 ISO 虚拟机磁盘列表补出安装光盘 | active | regression | console.services.virtual_machine.VirtualMachineService.list_vm_disks | console/tests/vm_disk_installer_compat_test.py::VMInstallerMediaCompatUnitTests.test_get_vm_runtime_config_includes_boot_source_format<br>console/tests/vm_disk_installer_compat_test.py::VMInstallerMediaCompatUnitTests.test_list_vm_disks_falls_back_to_asset_format_for_legacy_iso_vm_without_runtime_hint |
| rainbond-console.vm-disks.native-selected-iso-layout | Keep verified native ISO visible after normal root volume save | active | regression | VirtualMachineService.list_vm_disks | console/tests/vm_source_media_layout_test.py::VMSourceMediaLayoutTests::test_normal_root_volume_round_trip_keeps_native_selected_verified_iso_visible |
| rainbond-console.vm-export.asset-ready-storage-status | 虚拟机资产就绪需要 ready 状态与镜像地址 | active | regression | console.services.virtual_machine.VirtualMachineService.is_vm_asset_ready | console/tests/vm_create_flow_regression_test.py |
| rainbond-console.vm-live-migration-unique-disk-path | resolve_vm_volume_path 为虚拟机热迁移分配唯一磁盘路径 | active | regression | console.services.app_config.volume_service.AppVolumeService.resolve_vm_volume_path | console/tests/vm_live_migration_storage_test.py::VMLiveMigrationStorageTests.test_resolve_vm_volume_path_allocates_unique_disk_suffix_for_duplicate_vm_device_path<br>console/tests/vm_live_migration_storage_test.py::VMLiveMigrationStorageTests.test_resolve_vm_volume_path_keeps_existing_path_when_editing_same_vm_device_type |
| rainbond-console.vm-run.disk-asset-create | 从现有磁盘资产创建虚拟机时复用已就绪运行时镜像 | active | regression | console.views.app_create.vm_run.VMRunCreateView.post | console/tests/vm_asset_instantiation_test.py::VMAssetInstantiationTests::test_vm_run_create_from_existing_disk_asset_reuses_ready_runtime_image<br>console/tests/vm_asset_instantiation_test.py::VMAssetInstantiationTests::test_vm_run_create_uses_requested_format_for_suffixless_existing_disk_asset_import |
| rainbond-console.vm-run.vm-export-ignore-stale-boot-mode | resolve_vm_boot_mode 对 Windows ISO 忽略过期资产启动模式 | active | regression | console.services.virtual_machine.VirtualMachineService.resolve_vm_boot_mode | console/tests/vm_create_flow_regression_test.py |
| rainbond-console.vm-run.vm-export-multi-disk-create | 虚拟机运行创建支持多磁盘资产实例化 | active | regression | console.views.app_create.vm_run.VMRunCreateView.post | console/tests/vm_asset_instantiation_test.py |
| rainbond-console.vm-source.qualified-existing-artifact | 已验证桌面磁盘制品复用无需原始来源 | active | regression | console.views.app_create.vm_run.VMRunCreateView.post | console/tests/vm_qualified_existing_test.py |
| rainbond-console.vm-source.trusted-media | 按可信构建媒体投影启动类型并保留原始来源 | active | regression | console.services.virtual_machine.VirtualMachineService._resolve_vm_source_media | console/tests/vm_source_media_test.py<br>console/tests/vm_source_media_layout_test.py |

## 详情

### 创建应用备份

- Capability ID: `console.app-backup.create`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.views.center_pool.groupapp_backup.GroupAppsBackupView.post`
- 代码路径: `console/views/center_pool/groupapp_backup.py`, `console/services/backup_service.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsBackupViewWorkflowTests.test_post_starts_group_backup`

### 备份不存在的应用时返回 404

- Capability ID: `console.app-backup.create-group-missing`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.backup_service.GroupAppBackupService.get_group_app_metadata`
- 代码路径: `console/services/backup_service.py`
- 测试路径: `console/tests/backup_service_test.py::GroupAppBackupMetadataTests.test_get_group_app_metadata_keeps_valid_empty_group_metadata`, `console/tests/backup_service_test.py::GroupAppBackupMetadataTests.test_get_group_app_metadata_rejects_missing_group_before_collecting_components`

### 组件使用自定义存储时阻止备份

- Capability ID: `console.app-backup.custom-volume-guard`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.center_pool.groupapp_backup.GroupAppsBackupView.post`
- 代码路径: `console/views/center_pool/groupapp_backup.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsBackupViewWorkflowTests.test_post_rejects_custom_volume_usage`

### 删除应用备份

- Capability ID: `console.app-backup.delete`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.views.center_pool.groupapp_backup.GroupAppsBackupView.delete`
- 代码路径: `console/views/center_pool/groupapp_backup.py`, `console/services/backup_service.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsBackupViewWorkflowTests.test_delete_removes_group_backup`

### 删除应用备份前必须提供备份 ID

- Capability ID: `console.app-backup.delete-id-required`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.center_pool.groupapp_backup.GroupAppsBackupView.delete`
- 代码路径: `console/views/center_pool/groupapp_backup.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsBackupViewWorkflowTests.test_delete_requires_backup_id`

### 备份进行中时阻止删除该备份记录

- Capability ID: `console.app-backup.delete-in-progress`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.backup_service.GroupAppBackupService.delete_group_backup_by_backup_id`
- 代码路径: `console/services/backup_service.py`
- 测试路径: `console/tests/backup_service_test.py::GroupAppBackupServiceDeleteInProgressTests`

### 删除备份时状态查询失败返回错误

- Capability ID: `console.app-backup.delete-status-lookup-failure`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.center_pool.groupapp_backup.GroupAppsBackupView.delete`
- 代码路径: `console/views/center_pool/groupapp_backup.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsBackupViewWorkflowTests.test_delete_returns_error_when_status_lookup_fails`

### 导出应用备份

- Capability ID: `console.app-backup.export`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.views.center_pool.groupapp_backup.GroupAppsBackupExportView.get`
- 代码路径: `console/views/center_pool/groupapp_backup.py`, `console/services/backup_service.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsBackupTransferWorkflowTests.test_export_returns_attachment_response`

### 应用备份导出失败时返回错误

- Capability ID: `console.app-backup.export-failure`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.center_pool.groupapp_backup.GroupAppsBackupExportView.get`
- 代码路径: `console/views/center_pool/groupapp_backup.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsBackupTransferWorkflowTests.test_export_returns_error_when_service_fails`

### 导出备份时拦截不存在的应用组

- Capability ID: `console.app-backup.export-group-missing`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.center_pool.groupapp_backup.GroupAppsBackupExportView.get`
- 代码路径: `console/views/center_pool/groupapp_backup.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsBackupTransferWorkflowTests.test_export_rejects_missing_group`

### 导出应用备份前必须提供组 ID

- Capability ID: `console.app-backup.export-group-required`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.center_pool.groupapp_backup.GroupAppsBackupExportView.get`
- 代码路径: `console/views/center_pool/groupapp_backup.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsBackupTransferWorkflowTests.test_export_requires_group_id`

### 导出备份前必须提供备份 ID

- Capability ID: `console.app-backup.export-id-required`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.center_pool.groupapp_backup.GroupAppsBackupExportView.get`
- 代码路径: `console/views/center_pool/groupapp_backup.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsBackupTransferWorkflowTests.test_export_requires_backup_id`

### 导出备份时拦截不存在的团队

- Capability ID: `console.app-backup.export-team-missing`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.center_pool.groupapp_backup.GroupAppsBackupExportView.get`
- 代码路径: `console/views/center_pool/groupapp_backup.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsBackupTransferWorkflowTests.test_export_rejects_missing_team`

### 导出应用备份前必须提供团队名

- Capability ID: `console.app-backup.export-teamname-required`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.center_pool.groupapp_backup.GroupAppsBackupExportView.get`
- 代码路径: `console/views/center_pool/groupapp_backup.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsBackupTransferWorkflowTests.test_export_requires_team_name`

### 强制备份时跳过前置校验

- Capability ID: `console.app-backup.force-bypass-guards`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.center_pool.groupapp_backup.GroupAppsBackupView.post`
- 代码路径: `console/views/center_pool/groupapp_backup.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsBackupViewWorkflowTests.test_post_force_bypasses_backup_guards`

### 创建应用备份前必须提供组 ID

- Capability ID: `console.app-backup.group-required`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.center_pool.groupapp_backup.GroupAppsBackupView.post`
- 代码路径: `console/views/center_pool/groupapp_backup.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsBackupViewWorkflowTests.test_post_requires_group_id`

### 导入应用备份

- Capability ID: `console.app-backup.import`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.views.center_pool.groupapp_backup.GroupAppsBackupImportView.post`
- 代码路径: `console/views/center_pool/groupapp_backup.py`, `console/services/backup_service.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsBackupTransferWorkflowTests.test_import_creates_restore_record`

### 应用备份导入失败时返回错误

- Capability ID: `console.app-backup.import-failure`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.center_pool.groupapp_backup.GroupAppsBackupImportView.post`
- 代码路径: `console/views/center_pool/groupapp_backup.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsBackupTransferWorkflowTests.test_import_returns_error_when_service_fails`

### 导入备份前必须上传备份文件

- Capability ID: `console.app-backup.import-file-required`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.center_pool.groupapp_backup.GroupAppsBackupImportView.post`
- 代码路径: `console/views/center_pool/groupapp_backup.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsBackupTransferWorkflowTests.test_import_requires_file`

### 拦截超大备份导入文件

- Capability ID: `console.app-backup.import-file-size-guard`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.center_pool.groupapp_backup.GroupAppsBackupImportView.post`
- 代码路径: `console/views/center_pool/groupapp_backup.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsBackupTransferWorkflowTests.test_import_rejects_file_larger_than_limit`

### 导入应用备份前必须提供组 ID

- Capability ID: `console.app-backup.import-group-required`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.center_pool.groupapp_backup.GroupAppsBackupImportView.post`
- 代码路径: `console/views/center_pool/groupapp_backup.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsBackupTransferWorkflowTests.test_import_requires_group_id`

### 查询团队全部备份列表

- Capability ID: `console.app-backup.list-all`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.views.center_pool.groupapp_backup.AllTeamGroupAppsBackupView.get`
- 代码路径: `console/views/center_pool/groupapp_backup.py`, `console/services/backup_service.py`
- 测试路径: `console/tests/groupapp_backup_listing_test.py::GroupAppsBackupListingTests.test_all_team_group_apps_backup_view_marks_deleted_groups`

### 查询单个应用备份列表

- Capability ID: `console.app-backup.list-by-app`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.views.center_pool.groupapp_backup.TeamGroupAppsBackupView.get`
- 代码路径: `console/views/center_pool/groupapp_backup.py`, `console/services/backup_service.py`
- 测试路径: `console/tests/groupapp_backup_listing_test.py::GroupAppsBackupListingTests.test_team_group_apps_backup_view_returns_backup_list`

### 查询应用备份列表时必须提供组 ID

- Capability ID: `console.app-backup.list-by-app-group-required`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.center_pool.groupapp_backup.TeamGroupAppsBackupView.get`
- 代码路径: `console/views/center_pool/groupapp_backup.py`
- 测试路径: `console/tests/groupapp_backup_listing_test.py::GroupAppsBackupListingTests.test_team_group_apps_backup_view_requires_group_id`

### 查询应用备份状态列表

- Capability ID: `console.app-backup.list-status`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.views.center_pool.groupapp_backup.GroupAppsBackupStatusView.get`
- 代码路径: `console/views/center_pool/groupapp_backup.py`, `console/services/backup_service.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsBackupStatusViewTests.test_get_returns_backup_status_list_without_internal_server_info`

### 备份状态列表不存在时返回成功空结果

- Capability ID: `console.app-backup.list-status-empty`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.center_pool.groupapp_backup.GroupAppsBackupStatusView.get`
- 代码路径: `console/views/center_pool/groupapp_backup.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsBackupStatusViewTests.test_get_returns_success_when_status_not_found`

### 备份状态列表查询失败时返回错误

- Capability ID: `console.app-backup.list-status-failure`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.center_pool.groupapp_backup.GroupAppsBackupStatusView.get`
- 代码路径: `console/views/center_pool/groupapp_backup.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsBackupStatusViewTests.test_get_returns_error_when_status_query_fails`

### 查询备份状态列表时必须提供组 ID

- Capability ID: `console.app-backup.list-status-group-required`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.center_pool.groupapp_backup.GroupAppsBackupStatusView.get`
- 代码路径: `console/views/center_pool/groupapp_backup.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsBackupStatusViewTests.test_get_requires_group_id`

### 创建应用备份前必须选择模式

- Capability ID: `console.app-backup.mode-required`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.center_pool.groupapp_backup.GroupAppsBackupView.post`
- 代码路径: `console/views/center_pool/groupapp_backup.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsBackupViewWorkflowTests.test_post_requires_backup_mode`

### 创建应用备份前必须填写说明

- Capability ID: `console.app-backup.note-required`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.center_pool.groupapp_backup.GroupAppsBackupView.post`
- 代码路径: `console/views/center_pool/groupapp_backup.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsBackupViewWorkflowTests.test_post_requires_backup_note`

### 对象存储未配置时标记备份列表状态

- Capability ID: `console.app-backup.object-storage-unconfigured`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.center_pool.groupapp_backup.TeamGroupAppsBackupView.get`
- 代码路径: `console/views/center_pool/groupapp_backup.py`
- 测试路径: `console/tests/groupapp_backup_listing_test.py::GroupAppsBackupListingTests.test_team_group_apps_backup_view_marks_object_storage_unconfigured`

### 查询应用备份状态

- Capability ID: `console.app-backup.query-status`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.views.center_pool.groupapp_backup.GroupAppsBackupView.get`
- 代码路径: `console/views/center_pool/groupapp_backup.py`, `console/services/backup_service.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsBackupViewWorkflowTests.test_get_returns_group_backup_status`

### 查询单个备份状态失败时返回错误

- Capability ID: `console.app-backup.query-status-failure`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.center_pool.groupapp_backup.GroupAppsBackupView.get`
- 代码路径: `console/views/center_pool/groupapp_backup.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsBackupViewWorkflowTests.test_get_returns_error_when_status_query_fails`

### 查询备份状态时必须提供备份 ID

- Capability ID: `console.app-backup.query-status-guard`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.center_pool.groupapp_backup.GroupAppsBackupView.get`
- 代码路径: `console/views/center_pool/groupapp_backup.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsBackupViewWorkflowTests.test_get_requires_backup_id`

### 按当前 region 应用范围限制备份组件

- Capability ID: `console.app-backup.region-app-scope`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.backup_service.GroupAppBackupService._get_effective_group_services`
- 代码路径: `console/services/backup_service.py`
- 测试路径: `console/tests/backup_service_test.py::GroupAppBackupServiceScopeTests`

### 有状态组件未关闭时阻止备份

- Capability ID: `console.app-backup.state-service-guard`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.center_pool.groupapp_backup.GroupAppsBackupView.post`
- 代码路径: `console/views/center_pool/groupapp_backup.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsBackupViewWorkflowTests.test_post_rejects_running_stateful_services`

### 隐藏备份状态中的内部服务端信息

- Capability ID: `console.app-backup.status-sanitize`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.center_pool.groupapp_backup.GroupAppsBackupStatusView.get`
- 代码路径: `console/views/center_pool/groupapp_backup.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsBackupStatusViewWorkflowTests.test_get_returns_backup_status_list_without_internal_server_info`

### 备份版本与平台版本不一致时阻止恢复

- Capability ID: `console.app-backup.version-check`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.backup_data_service.PlatformDataBackupServices.version_than`
- 代码路径: `console/services/backup_data_service.py`
- 测试路径: `console/tests/backup_data_service_version_than_test.py::VersionThanTests`

### 将检测出的组件 cmd 和 args 持久化为 YAML 数组

- Capability ID: `console.app-check.cmd-args-yaml`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app_check_service.AppCheckService.save_service_info`
- 代码路径: `console/services/app_check_service.py`
- 测试路径: `console/tests/app_check_k8s_attribute_test.py::AppCheckK8sAttributeTests`

### 创建应用配置组

- Capability ID: `console.app-config-group.create`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.app_config_group.AppConfigGroupService.create_config_group`
- 代码路径: `console/services/app_config_group.py`, `console/views/app_config_group.py`
- 测试路径: `console/tests/app_config_group_service_test.py::AppConfigGroupServiceWorkflowTests.test_create_config_group_creates_remote_and_local_records`

### 删除应用配置组

- Capability ID: `console.app-config-group.delete`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.app_config_group.AppConfigGroupService.delete_config_group`
- 代码路径: `console/services/app_config_group.py`, `console/views/app_config_group.py`
- 测试路径: `console/tests/app_config_group_service_test.py::AppConfigGroupServiceWorkflowTests.test_delete_config_group_deletes_remote_and_local_records`

### 查看应用配置组详情

- Capability ID: `console.app-config-group.get`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.app_config_group.AppConfigGroupService.get_config_group`
- 代码路径: `console/services/app_config_group.py`, `console/views/app_config_group.py`
- 测试路径: `console/tests/app_config_group_service_test.py::AppConfigGroupServiceWorkflowTests.test_get_config_group_returns_built_response`

### 查询应用配置组列表

- Capability ID: `console.app-config-group.list`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.app_config_group.AppConfigGroupService.list_config_groups`
- 代码路径: `console/services/app_config_group.py`, `console/views/app_config_group.py`
- 测试路径: `console/tests/app_config_group_service_test.py::AppConfigGroupServiceWorkflowTests.test_list_config_groups_returns_items_and_total`

### 更新应用配置组

- Capability ID: `console.app-config-group.update`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.app_config_group.AppConfigGroupService.update_config_group`
- 代码路径: `console/services/app_config_group.py`, `console/views/app_config_group.py`
- 测试路径: `console/tests/app_config_group_service_test.py::AppConfigGroupServiceWorkflowTests.test_update_config_group_updates_remote_and_local_records`

### 应用配置存储服务模块导出

- Capability ID: `console.app-config.volume-service-module-export`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `package_function`
- 业务入口: `console.services.app_config.volume_service.volume_service`
- 代码路径: `console/services/app_config/volume_service.py`, `console/services/app_config/__init__.py`
- 测试路径: `console/tests/app_config_volume_service_import_test.py::AppConfigVolumeServiceImportTests.test_volume_service_module_exports_package_singleton`

### 获取组件配置可用集群资源

- Capability ID: `console.app-create.available-resources`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.app_create.available_resources.AvailableResourcesView.get`
- 代码路径: `console/services/available_resources_service.py`, `console/views/app_create/available_resources.py`, `console/urls/__init__.py`
- 测试路径: `console/tests/available_resources_test.py::AvailableResourcesServiceTests,AvailableResourcesViewTests`

### App creator full permissions

- Capability ID: `console.app-creator.full-permissions`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.perm_services.UserKindPermService.get_user_perms`
- 代码路径: `console/services/perm_services.py`
- 测试路径: `console/tests/perm_services_test.py`

### 查询应用导出状态

- Capability ID: `console.app-export.query-status`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.app_import_and_export_service.AppExportService.get_export_status`
- 代码路径: `console/services/app_import_and_export_service.py`
- 测试路径: `console/tests/app_import_and_export_service_test.py::AppExportServiceMetadataTestCase.test_get_export_status_updates_exporting_record_and_wraps_download_url`

### 放弃应用导入

- Capability ID: `console.app-import.abandon`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.views.center_pool.app_import.CenterAppImportView.delete`
- 代码路径: `console/views/center_pool/app_import.py`, `console/services/app_import_and_export_service.py`
- 测试路径: `console/tests/app_import_and_export_service_test.py::CenterAppImportViewWorkflowTestCase.test_delete_abandons_import`

### 创建导入目录

- Capability ID: `console.app-import.create-dir`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.views.center_pool.app_import.CenterAppTarballDirView.post`
- 代码路径: `console/views/center_pool/app_import.py`, `console/services/app_import_and_export_service.py`
- 测试路径: `console/tests/app_import_and_export_service_test.py::AppImportPreparationWorkflowTestCase.test_tarball_dir_post_creates_import_dir`

### 删除导入目录

- Capability ID: `console.app-import.delete-dir`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.views.center_pool.app_import.CenterAppTarballDirView.delete`
- 代码路径: `console/views/center_pool/app_import.py`, `console/services/app_import_and_export_service.py`
- 测试路径: `console/tests/app_import_and_export_service_test.py::AppImportPreparationWorkflowTestCase.test_tarball_dir_delete_removes_import_dir`

### 处理导入应用模板身份冲突

- Capability ID: `console.app-import.identity-collision`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app_import_and_export_service.AppImportService.__save_enterprise_import_info`
- 代码路径: `console/services/app_import_and_export_service.py`
- 测试路径: `console/tests/app_import_and_export_service_test.py::AppImportServiceMetadataTestCase.test_save_enterprise_import_info_splits_same_key_when_name_differs`, `console/tests/app_import_and_export_service_test.py::AppImportServiceMetadataTestCase.test_save_enterprise_import_info_keeps_same_key_and_name_as_multiple_versions`, `console/tests/app_import_and_export_service_test.py::AppImportServiceMetadataTestCase.test_save_enterprise_import_info_splits_same_key_name_version_when_content_differs`

### 初始化应用导入

- Capability ID: `console.app-import.init`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.views.center_pool.app_import.EnterpriseAppImportInitView.post`
- 代码路径: `console/views/center_pool/app_import.py`, `console/services/app_import_and_export_service.py`
- 测试路径: `console/tests/app_import_and_export_service_test.py::AppImportPreparationWorkflowTestCase.test_enterprise_import_init_creates_record_when_none_exists`

### 查询导入目录中的应用包

- Capability ID: `console.app-import.list-dir`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.views.center_pool.app_import.CenterAppTarballDirView.get`
- 代码路径: `console/views/center_pool/app_import.py`, `console/services/app_import_and_export_service.py`
- 测试路径: `console/tests/app_import_and_export_service_test.py::AppImportPreparationWorkflowTestCase.test_tarball_dir_get_lists_imported_packages`

### 查询 OpenAPI 应用导入状态

- Capability ID: `console.app-import.openapi-query-status`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app_import_and_export_service.AppImportService.openapi_deploy_app_get_import_by_event_id`
- 代码路径: `console/services/app_import_and_export_service.py`
- 测试路径: `console/tests/app_import_and_export_service_test.py::AppImportStatusUpdateTestCase.test_openapi_deploy_app_get_import_by_event_id_skips_unchanged_status_save`

### 查询应用导入状态

- Capability ID: `console.app-import.query-status`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.views.center_pool.app_import.CenterAppImportView.get`
- 代码路径: `console/views/center_pool/app_import.py`, `console/services/app_import_and_export_service.py`
- 测试路径: `console/tests/app_import_and_export_service_test.py::CenterAppImportViewWorkflowTestCase.test_get_returns_import_status`, `console/tests/app_import_and_export_service_test.py::CenterAppImportViewWorkflowTestCase.test_get_preserves_database_error_when_transaction_is_broken`, `console/tests/app_import_and_export_service_test.py::AppImportStatusUpdateTestCase.test_get_and_update_import_by_event_id_skips_unchanged_running_status_save`, `console/tests/app_import_and_export_service_test.py::AppImportStatusUpdateTestCase.test_get_and_update_import_by_event_id_saves_partial_success_once`

### 开始应用导入

- Capability ID: `console.app-import.start`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.views.center_pool.app_import.CenterAppImportView.post`
- 代码路径: `console/views/center_pool/app_import.py`, `console/services/app_import_and_export_service.py`
- 测试路径: `console/tests/app_import_and_export_service_test.py::CenterAppImportViewWorkflowTestCase.test_post_starts_app_import`

### 端口绑定失败时记录并返回，且不跳过后续端口

- Capability ID: `console.app-migrate.port-bind-failure-visible`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.groupapp_recovery.groupapps_migrate.GroupappsMigrateService.__save_port`
- 代码路径: `console/services/groupapp_recovery/groupapps_migrate.py`
- 测试路径: `console/tests/groupapps_migrate_save_port_test.py::SavePortHttpFailureVisibleTest.test_first_port_failure_does_not_skip_second_and_is_reported`

### 清理旧应用时拦截已删除的原组

- Capability ID: `console.app-migration.cleanup-group-missing`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.center_pool.groupapp_migration.GroupAppsView.delete`
- 代码路径: `console/views/center_pool/groupapp_migration.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsMigrationCleanupTests.test_delete_rejects_missing_original_group`

### 清理旧应用前必须提供原组 ID

- Capability ID: `console.app-migration.cleanup-group-required`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.center_pool.groupapp_migration.GroupAppsView.delete`
- 代码路径: `console/views/center_pool/groupapp_migration.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsMigrationCleanupTests.test_delete_requires_group_id`

### 清理旧应用前必须提供恢复后的组 ID

- Capability ID: `console.app-migration.cleanup-new-group-required`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.center_pool.groupapp_migration.GroupAppsView.delete`
- 代码路径: `console/views/center_pool/groupapp_migration.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsMigrationCleanupTests.test_delete_requires_new_group_id`

### 恢复后清理旧应用数据

- Capability ID: `console.app-migration.cleanup-old-app`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.views.center_pool.groupapp_migration.GroupAppsView.delete`
- 代码路径: `console/views/center_pool/groupapp_migration.py`, `console/services/app_actions/app_manage.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsMigrationCleanupTests.test_delete_cleans_old_group_after_restore`

### 恢复到当前组时跳过清理

- Capability ID: `console.app-migration.cleanup-same-group-noop`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.center_pool.groupapp_migration.GroupAppsView.delete`
- 代码路径: `console/views/center_pool/groupapp_migration.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsMigrationCleanupTests.test_delete_skips_cleanup_when_restored_to_same_group`

### 清理旧应用时拦截不存在的新组

- Capability ID: `console.app-migration.cleanup-target-group-missing`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.center_pool.groupapp_migration.GroupAppsView.delete`
- 代码路径: `console/views/center_pool/groupapp_migration.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsMigrationCleanupTests.test_delete_rejects_missing_restored_group`

### 查询应用迁移状态

- Capability ID: `console.app-migration.query-status`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.views.center_pool.groupapp_migration.GroupAppsMigrateView.get`
- 代码路径: `console/views/center_pool/groupapp_migration.py`, `console/services/groupapp_recovery/groupapps_migrate.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsMigrationViewWorkflowTests.test_get_returns_migration_status`

### 迁移记录不存在时返回未找到

- Capability ID: `console.app-migration.record-missing`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.center_pool.groupapp_migration.GroupAppsMigrateView.get`
- 代码路径: `console/views/center_pool/groupapp_migration.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsMigrationViewWorkflowTests.test_get_returns_not_found_when_record_missing`

### 查询迁移状态时必须提供恢复 ID

- Capability ID: `console.app-migration.restore-id-required`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.center_pool.groupapp_migration.GroupAppsMigrateView.get`
- 代码路径: `console/views/center_pool/groupapp_migration.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsMigrationViewWorkflowTests.test_get_requires_restore_id`

### 启动应用迁移

- Capability ID: `console.app-migration.start`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.views.center_pool.groupapp_migration.GroupAppsMigrateView.post`
- 代码路径: `console/views/center_pool/groupapp_migration.py`, `console/services/groupapp_recovery/groupapps_migrate.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsMigrationViewWorkflowTests.test_post_starts_group_migration`

### 拦截团队无权限的迁移目标集群

- Capability ID: `console.app-migration.target-region-guard`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.center_pool.groupapp_migration.GroupAppsMigrateView.post`
- 代码路径: `console/views/center_pool/groupapp_migration.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsMigrationViewWorkflowTests.test_post_rejects_region_without_team_access`

### 拦截不存在的迁移目标团队

- Capability ID: `console.app-migration.target-team-missing`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.center_pool.groupapp_migration.GroupAppsMigrateView.post`
- 代码路径: `console/views/center_pool/groupapp_migration.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsMigrationViewWorkflowTests.test_post_rejects_missing_target_team`

### 启动应用迁移前必须指定目标团队

- Capability ID: `console.app-migration.team-required`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.center_pool.groupapp_migration.GroupAppsMigrateView.post`
- 代码路径: `console/views/center_pool/groupapp_migration.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsMigrationViewWorkflowTests.test_post_requires_target_team`

### 查询未完成的应用迁移记录

- Capability ID: `console.app-migration.unfinished-record`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.views.center_pool.groupapp_migration.MigrateRecordView.get`
- 代码路径: `console/views/center_pool/groupapp_migration.py`, `console/repositories/migration_repo.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsMigrateRecordViewTests.test_get_returns_unfinished_migration_record`

### 无未完成迁移记录时返回已完成状态

- Capability ID: `console.app-migration.unfinished-record-empty`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.center_pool.groupapp_migration.MigrateRecordView.get`
- 代码路径: `console/views/center_pool/groupapp_migration.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsMigrateRecordViewTests.test_get_returns_finished_when_no_unfinished_record`

### 查询未完成迁移记录时必须提供 group_uuid

- Capability ID: `console.app-migration.unfinished-record-guard`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.center_pool.groupapp_migration.MigrateRecordView.get`
- 代码路径: `console/views/center_pool/groupapp_migration.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsMigrateRecordViewTests.test_get_requires_group_uuid`

### 目标团队无可用集群时阻止迁移

- Capability ID: `console.app-migration.usable-region-guard`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.center_pool.groupapp_migration.GroupAppsMigrateView.post`
- 代码路径: `console/views/center_pool/groupapp_migration.py`
- 测试路径: `console/tests/groupapp_backup_migration_test.py::GroupAppsMigrationViewWorkflowTests.test_post_rejects_when_target_team_has_no_usable_regions`

### 按团队区域批量读取应用访问组件和端口

- Capability ID: `console.app-overview.group-visit-batched-access`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.views.app_overview.AppGroupVisitView.get`
- 代码路径: `console/views/app_overview.py`, `console/repositories/app.py`, `console/services/app_config/port_service.py`
- 测试路径: `console/tests/app_group_visit_view_test.py::AppGroupVisitBatchAccessTestCase`

### Keep application access links resilient to stale components

- Capability ID: `console.app-overview.group-visit-resilience`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `GET /console/teams/{team_name}/group/service/visit`
- 代码路径: `console/views/app_overview.py`
- 测试路径: `console/tests/app_group_visit_view_test.py::AppGroupVisitViewTestCase`

### App Publish Candidates

- Capability ID: `console.app-publish.candidates`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.app-publish.candidates]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_app_publish_candidates_returns_models`

### 应用详情路由仅接受数字 ID

- Capability ID: `console.app-route.numeric-id`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.urls[/teams/{tenantName}/groups/{app_id}]`
- 代码路径: `console/urls/__init__.py`
- 测试路径: `console/tests/group_route_test.py::GroupRouteTests.test_group_detail_route_accepts_numeric_id`, `console/tests/group_route_test.py::GroupRouteTests.test_group_detail_route_rejects_reserved_word_as_id`

### 垂直伸缩未传 GPU 时保留组件当前值

- Capability ID: `console.app-scale.vertical-gpu-default`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app_actions.app_manage.AppManageService.vertical_upgrade`
- 代码路径: `console/services/app_actions/app_manage.py`
- 测试路径: `console/tests/vertical_upgrade_gpu_test.py::VerticalUpgradeGPUTests.test_omitted_gpu_keeps_current_value_instead_of_null`, `console/tests/vertical_upgrade_gpu_test.py::VerticalUpgradeGPUTests.test_omitted_gpu_defaults_to_zero_when_current_is_none`, `console/tests/vertical_upgrade_gpu_test.py::VerticalUpgradeGPUTests.test_explicit_gpu_is_applied_and_sent_to_region`

### App Share Complete

- Capability ID: `console.app-share.complete`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.app-share.complete]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_complete_app_share_calls_share_service_complete`

### App Share Create Record

- Capability ID: `console.app-share.create-record`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.app-share.create-record]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_app_share_record_supports_snapshot_mode`

### App Share Events

- Capability ID: `console.app-share.events`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.app-share.events]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_list_app_share_events_returns_service_and_plugin_events`

### App Share Get Event

- Capability ID: `console.app-share.get-event`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.app-share.get-event]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_app_share_event_returns_event_status`

### App Share Giveup

- Capability ID: `console.app-share.giveup`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.app-share.giveup]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_giveup_app_share_deletes_draft_record`

### App Share Info

- Capability ID: `console.app-share.info`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.app-share.info]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_app_share_info_returns_snapshot_payload`

### App Share Start Event

- Capability ID: `console.app-share.start-event`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.app-share.start-event]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_start_app_share_event_calls_sync_event`

### App Share Submit Info

- Capability ID: `console.app-share.submit-info`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.app-share.submit-info]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_submit_app_share_info_calls_share_service`

### 根据组件状态聚合 Rainbond 应用状态

- Capability ID: `console.app-status.aggregate-rainbond-components`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.group_service.GroupService.get_app_status`
- 代码路径: `console/services/group_service.py`, `console/services/topological_services.py`
- 测试路径: `console/tests/group_service_test.py::GroupServiceAppStatusAggregationTests.test_get_app_status_uses_component_aggregation_for_rainbond_apps`

### 将关闭与未部署组件组合识别为应用已关闭

- Capability ID: `console.app-status.closed-with-undeploy-components`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.topological_services.TopologicalService.get_app_status`
- 代码路径: `console/services/topological_services.py`
- 测试路径: `console/tests/topological_service_test.py::TopologicalServiceAppStatusTests.test_closed_and_undeploy_components_make_app_closed`

### 当组件为关闭或未部署时将列表应用状态聚合为关闭

- Capability ID: `console.app-status.list-closed-with-undeploy-components`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.group_service.GroupService._add_component_status_to_apps`
- 代码路径: `console/services/group_service.py`, `console/services/topological_services.py`
- 测试路径: `console/tests/group_service_test.py::GroupServiceAppStatusAggregationTests.test_add_component_status_to_apps_marks_closed_when_components_are_closed_or_undeploy`

### 区域应用映射缺失时回退组件状态

- Capability ID: `console.app-status.missing-region-app-fallback`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.group_service.GroupService.get_app_status`
- 代码路径: `console/services/group_service.py`
- 测试路径: `console/tests/group_service_test.py::GroupServiceAppStatusAggregationTests.test_get_app_status_uses_component_fallback_when_region_app_mapping_is_missing`

### 将运行中与异常混合组件识别为部分异常

- Capability ID: `console.app-status.partial-abnormal-mixed-components`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.topological_services.TopologicalService.get_app_status`
- 代码路径: `console/services/topological_services.py`
- 测试路径: `console/tests/topological_service_test.py::TopologicalServiceAppStatusTests.test_mixed_abnormal_components_make_app_partially_abnormal`

### 将 some_abnormal 组件识别为部分异常

- Capability ID: `console.app-status.partial-abnormal-some-abnormal`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.topological_services.TopologicalService.get_app_status`
- 代码路径: `console/services/topological_services.py`
- 测试路径: `console/tests/topological_service_test.py::TopologicalServiceAppStatusTests.test_some_abnormal_component_makes_app_partially_abnormal`

### 归一化集群应用状态返回（AppStatus TypedDict 落地）

- Capability ID: `console.app-status.region-status-typeddict`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.group_service.GroupService.get_app_status`
- 代码路径: `console/services/group_service.py`, `www/apiclient/regionapi.py`, `www/apiclient/region_types.py`
- 测试路径: `console/tests/group_app_status_typeddict_test.py::GroupAppStatusTypedDictTest`

### VM import building components keep app starting

- Capability ID: `console.app-status.vm-import-building-is-starting`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `service_method`
- 业务入口: `console.services.topological_services.TopologicalService.get_app_status`
- 代码路径: `console/services/topological_services.py`
- 测试路径: `console/tests/topological_service_test.py::TopologicalServiceAppStatusTests.test_building_components_make_app_starting`

### VM import restoring components keep app starting

- Capability ID: `console.app-status.vm-import-restoring-is-starting`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `service_method`
- 业务入口: `console.services.topological_services.TopologicalService.get_app_status`
- 代码路径: `console/services/topological_services.py`
- 测试路径: `console/tests/topological_service_test.py::TopologicalServiceAppStatusTests.test_restoring_components_make_app_starting`

### 将 waiting 组件识别为应用启动中

- Capability ID: `console.app-status.waiting-is-starting`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.topological_services.TopologicalService.get_app_status`
- 代码路径: `console/services/topological_services.py`
- 测试路径: `console/tests/topological_service_test.py::TopologicalServiceAppStatusTests.test_waiting_components_make_app_starting`

### App Upgrade Changes

- Capability ID: `console.app-upgrade.changes`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.app-upgrade.changes]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_app_upgrade_changes_returns_diff_payload`

### App Upgrade Create Record

- Capability ID: `console.app-upgrade.create-record`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.app-upgrade.create-record]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_app_upgrade_record_calls_upgrade_service`

### App Upgrade Deploy Record

- Capability ID: `console.app-upgrade.deploy-record`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.app-upgrade.deploy-record]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_deploy_app_upgrade_record_calls_deploy`

### App Upgrade Detail

- Capability ID: `console.app-upgrade.detail`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.app-upgrade.detail]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_app_upgrade_detail_returns_record_and_versions`

### App Upgrade Execute Record

- Capability ID: `console.app-upgrade.execute-record`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.app-upgrade.execute-record]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_execute_app_upgrade_record_calls_upgrade_service`

### 查询应用升级信息

- Capability ID: `console.app-upgrade.info`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_get_app_upgrade_info]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/market_app_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_app_upgrade_info_returns_upgrade_items`

### App Upgrade Last Record

- Capability ID: `console.app-upgrade.last-record`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.app-upgrade.last-record]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_app_last_upgrade_record_returns_snapshot_metadata`

### 离线模式展示本地应用升级详情

- Capability ID: `console.app-upgrade.local-offline-detail`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.app_upgrade.AppUpgradeInfoView.get`
- 代码路径: `console/views/app_upgrade.py`, `console/services/upgrade_services.py`
- 测试路径: `console/tests/app_upgrade_offline_test.py::AppUpgradeOfflineTests::test_offline_upgrade_info_view_calculates_local_details`

### OpenAPI 升级向记录创建传递 upgrade_group_id

- Capability ID: `console.app-upgrade.openapi-upgrade-group-id`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.upgrade_services.UpgradeService.openapi_upgrade_app_models`
- 代码路径: `console/services/upgrade_services.py`
- 测试路径: `console/tests/upgrade_services_test.py::OpenapiUpgradeGroupIdTests`

### App Upgrade Record

- Capability ID: `console.app-upgrade.record`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.app-upgrade.record]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_app_upgrade_record_returns_record_detail`

### 应用升级记录状态汇总

- Capability ID: `console.app-upgrade.record-status-summary`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.upgrade_services.UpgradeService._update_app_record_status`
- 代码路径: `console/services/upgrade_services.py`
- 测试路径: `console/tests/upgrade_services_test.py::UpgradeServiceRecordStatusTests`

### App Upgrade Records

- Capability ID: `console.app-upgrade.records`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.app-upgrade.records]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_query_app_upgrade_records_returns_paginated_items`

### 离线升级流程阻断远程应用市场访问

- Capability ID: `console.app-upgrade.remote-offline-market-guard`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.upgrade_services.UpgradeService.get_property_changes`
- 代码路径: `console/services/upgrade_services.py`, `console/services/market_app_service.py`
- 测试路径: `console/tests/app_upgrade_offline_test.py::AppUpgradeOfflineTests::test_remote_upgrade_details_skip_market_lookup_when_offline`, `console/tests/market_app_service_test.py::MarketAppServiceOfflineUpgradeTests::test_remote_component_versions_skip_market_lookup_when_offline`, `console/tests/market_app_service_test.py::MarketAppServiceOfflineUpgradeTests::test_remote_model_versions_skip_market_lookup_when_offline`, `console/tests/market_app_service_test.py::MarketAppServiceOfflineUpgradeTests::test_remote_record_versions_skip_market_lookup_when_offline`

### App Upgrade Rollback

- Capability ID: `console.app-upgrade.rollback`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.app-upgrade.rollback]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_rollback_app_upgrade_record_calls_restore`

### App Upgrade Rollback Records

- Capability ID: `console.app-upgrade.rollback-records`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.app-upgrade.rollback-records]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_app_rollback_records_returns_items`

### Upgrade details distinguish operation success from runtime readiness

- Capability ID: `console.app-upgrade.runtime-readiness`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.upgrade_services.UpgradeService.get_app_upgrade_record`
- 代码路径: `console/services/upgrade_services.py`
- 测试路径: `console/tests/upgrade_services_test.py::UpgradeRuntimeReadinessTests`

### 快照概览不关联模板部署任务

- Capability ID: `console.app-version.automatic-snapshot-api`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `GET /console/teams/{team}/groups/{app}/app-versions/overview`
- 代码路径: `console/views/app_version.py`
- 测试路径: `console/tests/app_version_test.py::AutomaticSnapshotOverviewContractTests`

### 自动快照等待全应用组件完成部署

- Capability ID: `console.app-version.automatic-snapshot-readiness`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app_version_auto_snapshot.AppVersionAutoSnapshotService._ready`
- 代码路径: `console/services/app_version_auto_snapshot.py`
- 测试路径: `console/tests/app_version_auto_snapshot_test.py::AutomaticSnapshotReadinessTests`

### 组件库部署成功后自动生成应用版本快照

- Capability ID: `console.app-version.automatic-snapshots`
- 状态: `retired`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.app_version_auto_snapshot.AppVersionAutoSnapshotService`
- 代码路径: `console/services/app_version_auto_snapshot.py`
- 测试路径: `console/tests/app_version_auto_snapshot_test.py::AutomaticAppSnapshotTests`

### 生成应用版本组件差异明细

- Capability ID: `console.app-version.component-diff-details`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.app_version_service._build_component_diff_details`
- 代码路径: `console/services/app_version_service.py`
- 测试路径: `console/tests/app_version_test.py::AppVersionServiceComponentDiffDetailTestCase.test_build_component_diff_details_tracks_added_removed_and_field_updates`, `console/tests/app_version_test.py::AppVersionServiceComponentDiffDetailTestCase.test_build_component_diff_details_tracks_connect_envs_and_other_changes`

### App Version Create App From Snapshot

- Capability ID: `console.app-version.create-app-from-snapshot`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.app-version.create-app-from-snapshot]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_app_from_snapshot_version_installs_hidden_template_into_new_app`

### 从快照版本创建应用时拒绝非法目标应用名

- Capability ID: `console.app-version.create-app-from-snapshot-invalid-name`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.app-version.create-app-from-snapshot-invalid-name]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_app_from_snapshot_version_returns_structured_details_for_illegal_target_app_name`

### 创建应用版本快照

- Capability ID: `console.app-version.create-snapshot`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.app_version.AppVersionSnapshotListView.post`
- 代码路径: `console/views/app_version.py`, `console/services/app_version_service.py`
- 测试路径: `console/tests/app_version_test.py::AppVersionSnapshotListViewPostTestCase`, `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_app_version_snapshot_calls_app_version_service`

### 删除应用版本回滚记录

- Capability ID: `console.app-version.delete-rollback-record`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.app_version.AppVersionRollbackRecordDetailView.delete`
- 代码路径: `console/views/app_version.py`, `console/services/app_version_service.py`
- 测试路径: `console/tests/app_version_test.py::AppVersionRollbackRecordViewTestCase.test_delete_removes_rollback_record`

### 删除应用版本快照

- Capability ID: `console.app-version.delete-snapshot`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.app_version.AppVersionSnapshotDetailView.delete`
- 代码路径: `console/views/app_version.py`, `console/services/app_version_service.py`
- 测试路径: `console/tests/app_version_test.py::AppVersionSnapshotDetailViewDeleteTestCase`

### 通过接口删除应用版本快照

- Capability ID: `console.app-version.delete-snapshot-endpoint`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.app_version.AppVersionSnapshotDetailView.delete`
- 代码路径: `console/views/app_version.py`
- 测试路径: `console/tests/app_version_test.py::AppVersionSnapshotDetailViewDeleteTestCase.test_delete_returns_success_response`

### 汇总应用版本差异

- Capability ID: `console.app-version.diff-summary`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.app_version_service._summarize_diff`
- 代码路径: `console/services/app_version_service.py`
- 测试路径: `console/tests/app_version_test.py::AppVersionServiceDiffSummaryTestCase.test_summarize_diff_keeps_real_component_changes`

### 清理应用版本隐藏模板记录

- Capability ID: `console.app-version.hidden-template-cleanup`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.market_app.market_app_service.delete_rainbond_app_all_info_by_id`
- 代码路径: `console/services/market_app/market_app.py`
- 测试路径: `console/tests/app_version_test.py::AppVersionTemplateDeleteTestCase.test_delete_rainbond_app_all_info_by_id_cleans_snapshot_relation`

### 创建应用版本隐藏模板

- Capability ID: `console.app-version.hidden-template-create`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.app_version_service.get_or_create_hidden_template`
- 代码路径: `console/services/app_version_service.py`
- 测试路径: `console/tests/app_version_test.py::AppVersionServiceHiddenTemplateTestCase`

### Full manual snapshots clear only stale scoped automatic snapshot warnings

- Capability ID: `console.app-version.manual-snapshot-acknowledgement`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app_version_auto_snapshot.AppVersionAutoSnapshotService.acknowledge_manual_snapshot`
- 代码路径: `console/services/app_version_auto_snapshot.py`, `console/services/app_version_service.py`
- 测试路径: `console/tests/app_version_auto_snapshot_test.py::ManualSnapshotAcknowledgementTests`, `console/tests/app_version_test.py::AppVersionSnapshotSourceVersionTests`

### 模板安装升级与回滚独立于应用快照

- Capability ID: `console.app-version.market-deploy-snapshot-hook`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.market_app.app_upgrade.AppUpgrade.upgrade`
- 代码路径: `console/services/market_app/app_upgrade.py`, `console/services/market_app/app_restore.py`
- 测试路径: `console/tests/app_version_test.py::MarketDeploymentSnapshotHookTests`

### 查看应用版本概览

- Capability ID: `console.app-version.overview`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.app_version_service.get_overview`
- 代码路径: `console/services/app_version_service.py`, `console/views/app_version.py`
- 测试路径: `console/tests/app_version_test.py::AppVersionServiceOverviewTestCase.test_get_overview_promotes_latest_successful_rollback_target_to_current_version`, `console/tests/app_version_test.py::AppVersionServiceOverviewTestCase.test_get_overview_keeps_latest_snapshot_as_current_version_when_newer_than_rollback`, `console/tests/app_version_test.py::AppVersionServiceOverviewTestCase.test_get_overview_promotes_partial_rollback_target_to_current_version`, `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_app_version_overview_returns_version_center_overview`

### 快照发布时转换网关请求头为市场对象格式

- Capability ID: `console.app-version.publish-snapshot-proxy-headers`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.mcp_query_service.MCPQueryService.publish_snapshot_to_store`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceSnapshotPublishTests`

### 回滚后生成构建任务

- Capability ID: `console.app-version.restore-builds`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.market_app.market_app.MarketApp._generate_builds`
- 代码路径: `console/services/market_app/market_app.py`
- 测试路径: `console/tests/app_version_test.py::MarketAppBuildGenerationTestCase.test_generate_builds_allows_components_without_source_metadata`

### 无来源信息时恢复组件

- Capability ID: `console.app-version.restore-component-without-source`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.market_app.app_restore.AppRestore._create_component`
- 代码路径: `console/services/market_app/app_restore.py`
- 测试路径: `console/tests/app_version_test.py::AppRestoreSnapshotCompatibilityTestCase.test_create_component_allows_snapshot_without_service_source`

### 回滚时恢复组件 K8s 属性

- Capability ID: `console.app-version.restore-k8s-attributes`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.market_app.new_app.NewApp._save_components`
- 代码路径: `console/services/market_app/new_app.py`
- 测试路径: `console/tests/app_version_test.py::NewAppSaveComponentsTestCase.test_save_components_overwrites_k8s_attributes_for_new_components`

### 兼容旧快照中的操作类型

- Capability ID: `console.app-version.restore-legacy-action-type`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.app_version_service.AppVersionRollbackRestore._create_component`
- 代码路径: `console/services/app_version_service.py`
- 测试路径: `console/tests/app_version_test.py::AppVersionRollbackRestoreActionTypeTestCase.test_create_component_keeps_snapshot_action_type_for_legacy_snapshot`

### 回滚时恢复组件来源信息

- Capability ID: `console.app-version.restore-update-service-sources`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.market_app.new_app.NewApp._update_components`
- 代码路径: `console/services/market_app/new_app.py`
- 测试路径: `console/tests/app_version_test.py::NewAppUpdateComponentsTestCase.test_update_components_overwrites_service_sources_when_snapshot_missing_source`

### 根据快照生成回滚目标应用

- Capability ID: `console.app-version.rollback-create-new-app`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.app_version_service.AppVersionRollbackRestore._create_new_app`
- 代码路径: `console/services/app_version_service.py`
- 测试路径: `console/tests/app_version_test.py::AppVersionRollbackRestoreSnapshotCoverageTestCase.test_create_new_app_restores_snapshot_components_missing_from_runtime`, `console/tests/app_version_test.py::AppVersionRollbackRestoreSnapshotCoverageTestCase.test_create_new_app_marks_changed_existing_components_for_update`

### 快照回滚历史记录当前基线版本

- Capability ID: `console.app-version.rollback-current-baseline`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app_version_service.AppVersionService.rollback_snapshot`
- 代码路径: `console/services/app_version_service.py`
- 测试路径: `console/tests/app_version_test.py::SnapshotRollbackCurrentBaselineTests`

### 生成回滚组件计划

- Capability ID: `console.app-version.rollback-plan`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.app_version_service._build_rollback_component_plan`
- 代码路径: `console/services/app_version_service.py`
- 测试路径: `console/tests/app_version_test.py::AppVersionServiceRollbackPlanTestCase.test_build_rollback_component_plan_marks_changed_and_restored_components`

### 查询应用版本回滚记录详情

- Capability ID: `console.app-version.rollback-record-detail`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.app_version.AppVersionRollbackRecordDetailView.get`
- 代码路径: `console/views/app_version.py`, `console/services/app_version_service.py`
- 测试路径: `console/tests/app_version_test.py::AppVersionRollbackRecordViewTestCase.test_detail_returns_single_rollback_record`

### 删除已完成的回滚记录

- Capability ID: `console.app-version.rollback-record-finished-delete`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.app_version_service.delete_rollback_record`
- 代码路径: `console/services/app_version_service.py`
- 测试路径: `console/tests/app_version_test.py::AppVersionRollbackRecordServiceTestCase.test_delete_rollback_record_removes_finished_record`

### 阻止删除进行中的回滚记录

- Capability ID: `console.app-version.rollback-record-guard`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.app_version_service.delete_rollback_record`
- 代码路径: `console/services/app_version_service.py`
- 测试路径: `console/tests/app_version_test.py::AppVersionRollbackRecordServiceTestCase.test_delete_rollback_record_rejects_unfinished_record`

### 查询应用版本回滚记录列表

- Capability ID: `console.app-version.rollback-record-list`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.app_version.AppVersionRollbackRecordListView.get`
- 代码路径: `console/views/app_version.py`, `console/services/app_version_service.py`
- 测试路径: `console/tests/app_version_test.py::AppVersionRollbackRecordViewTestCase.test_list_returns_rollback_records`

### 查询应用版本回滚记录

- Capability ID: `console.app-version.rollback-record-query`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.app_version_service.list_rollback_records`
- 代码路径: `console/services/app_version_service.py`
- 测试路径: `console/tests/app_version_test.py::AppVersionRollbackRecordServiceTestCase.test_list_rollback_records_filters_app_version_records`

### 查询前同步进行中的回滚记录

- Capability ID: `console.app-version.rollback-record-sync`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.app_version_service.get_rollback_record`
- 代码路径: `console/services/app_version_service.py`
- 测试路径: `console/tests/app_version_test.py::AppVersionRollbackRecordServiceTestCase.test_get_rollback_record_detail_syncs_unfinished_record`

### 回滚记录缺失时忽略状态更新

- Capability ID: `console.app-version.rollback-record-update-ignore-missing`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.market_app.app_restore.AppRestore._update_rollback_record`
- 代码路径: `console/services/market_app/app_restore.py`
- 测试路径: `console/tests/app_version_test.py::AppRestoreRollbackRecordTestCase.test_update_rollback_record_ignores_missing_record`

### 应用快照回滚精确选择记录的组件构建版本

- Capability ID: `console.app-version.rollback-recorded-build-version`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.app_version_service.AppVersionRollbackRestore`
- 代码路径: `console/services/app_version_service.py`
- 测试路径: `console/tests/app_version_test.py::SnapshotRollbackBuildVersionTests`

### 应用版本回滚时恢复缺失组件

- Capability ID: `console.app-version.rollback-restore-components`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.app_version_service.AppVersionRollbackRestore._create_new_app`
- 代码路径: `console/services/app_version_service.py`, `console/services/market_app/app_restore.py`
- 测试路径: `console/tests/app_version_test.py::AppVersionRollbackRestoreSnapshotCoverageTestCase`

### App Version Rollback Snapshot

- Capability ID: `console.app-version.rollback-snapshot`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.app-version.rollback-snapshot]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_rollback_app_version_snapshot_returns_rollback_record`

### 应用快照回滚同步恢复组件库安装版本

- Capability ID: `console.app-version.rollback-source-versions`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app_version_service.AppVersionRollbackRestore._restore_source_groups`
- 代码路径: `console/services/app_version_service.py`
- 测试路径: `console/tests/app_version_test.py::AppVersionRollbackRestoreSnapshotCoverageTestCase`

### 禁止回滚虚拟机应用版本快照

- Capability ID: `console.app-version.rollback-vm-snapshot-guard`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app_version_service.AppVersionService.rollback_snapshot`
- 代码路径: `console/services/app_version_service.py`
- 测试路径: `console/tests/app_version_test.py::AppVersionServiceRollbackVMSnapshotGuardTestCase`

### 阻止删除最新应用版本快照

- Capability ID: `console.app-version.snapshot-delete-guard`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.app_version_service.delete_snapshot`
- 代码路径: `console/services/app_version_service.py`
- 测试路径: `console/tests/app_version_test.py::AppVersionServiceDeleteSnapshotTestCase.test_delete_snapshot_rejects_latest_version`

### 删除历史应用版本快照

- Capability ID: `console.app-version.snapshot-delete-history`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.app_version_service.delete_snapshot`
- 代码路径: `console/services/app_version_service.py`
- 测试路径: `console/tests/app_version_test.py::AppVersionServiceDeleteSnapshotTestCase.test_delete_snapshot_removes_historical_version`

### 查看应用版本快照详情

- Capability ID: `console.app-version.snapshot-detail`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.app_version_service.get_snapshot_detail`
- 代码路径: `console/services/app_version_service.py`, `console/views/app_version.py`
- 测试路径: `console/tests/app_version_test.py::AppVersionServiceSnapshotDetailTestCase.test_get_snapshot_detail_includes_previous_version_and_field_diff`

### 无变更时跳过创建快照

- Capability ID: `console.app-version.snapshot-no-change`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.app_version.AppVersionSnapshotListView.post`
- 代码路径: `console/views/app_version.py`
- 测试路径: `console/tests/app_version_test.py::AppVersionSnapshotListViewPostTestCase.test_post_returns_no_change_message_when_snapshot_not_created`

### 应用快照历史分页与跨页差异

- Capability ID: `console.app-version.snapshot-pagination`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.app_version.AppVersionSnapshotListView.get`
- 代码路径: `console/views/app_version.py`, `console/services/app_version_service.py`
- 测试路径: `console/tests/app_version_test.py::AppVersionSnapshotPaginationTests`

### Serialize snapshot Kubernetes resource timestamps

- Capability ID: `console.app-version.snapshot-resource-datetime`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app_version_service.AppVersionService.create_snapshot`
- 代码路径: `console/services/app_version_service.py`
- 测试路径: `console/tests/app_snapshot_resource_datetime_test.py::SnapshotResourceDatetimeTests`

### App Version Snapshot Share Image Fallback

- Capability ID: `console.app-version.snapshot-share-image-fallback`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app_version_service`
- 代码路径: `console/services/app_version_service.py`, `console/views/app_version.py`
- 测试路径: `console/tests/app_version_test.py::AppVersionServiceTemplateNormalizationTestCase.test_assemble_app_template_falls_back_to_image_when_share_image_missing`

### 快照去重保留组件库来源版本变化

- Capability ID: `console.app-version.snapshot-source-version-dedup`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app_version_service.AppVersionService.create_snapshot`
- 代码路径: `console/services/app_version_service.py`
- 测试路径: `console/tests/app_version_test.py::AppVersionSnapshotSourceVersionTests`

### App Version Snapshots

- Capability ID: `console.app-version.snapshots`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.app-version.snapshots]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_list_app_version_snapshots_returns_versions`

### create_app_from_snapshot_version 工具暴露目标应用名约束

- Capability ID: `console.app-version.target-app-name-schema`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.list_tools[console.app-version.target-app-name-schema]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_create_app_from_snapshot_version_tool_exposes_target_app_name_constraints`

### 查看应用版本差异详情

- Capability ID: `console.app-version.view-diff`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.app_version_service._build_component_diff_details`
- 代码路径: `console/services/app_version_service.py`
- 测试路径: `console/tests/app_version_test.py::AppVersionServiceDiffSummaryTestCase`, `console/tests/app_version_test.py::AppVersionServiceComponentDiffDetailTestCase`

### 批量操作应用组件

- Capability ID: `console.app.batch-component-operation`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_operate_app]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/app_actions/app_manage.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_operate_app_calls_batch_operations`

### 校验 YAML 创建应用

- Capability ID: `console.app.check-yaml`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_check_yaml_app]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/compose_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_check_yaml_app_returns_compose_check_info`

### 关闭团队下所有组件

- Capability ID: `console.app.close-all`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_close_apps]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/app_actions/app_manage.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_close_apps_calls_batch_action`

### 复制应用组件到目标应用

- Capability ID: `console.app.copy`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_copy_app]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_copy_app_returns_target_app_and_gateway_rules`

### 获取应用复制信息

- Capability ID: `console.app.copy-info`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_get_copy_app_info]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/groupcopy_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_copy_app_info_returns_services`

### 应用复制时拦截无效的 services 参数

- Capability ID: `console.app.copy-services-guard`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.copy_app`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_copy_app_rejects_non_list_services`

### 创建应用

- Capability ID: `console.app.create`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_create_app]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/group_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_app_calls_group_service`, `console/tests/mcp_create_app_enterprise_test.py::MCPCreateAppEnterpriseTests`

### 从 YAML 创建应用

- Capability ID: `console.app.create-from-yaml`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_create_app_from_yaml]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/compose_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_app_from_yaml_creates_compose_record`

### 创建应用时自动生成 k8s_app 名称

- Capability ID: `console.app.create-k8s-name-autogen`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.app.create-k8s-name-autogen]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_app_generates_k8s_app_when_empty`, `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_app_generates_k8s_app_for_non_ascii_app_name`, `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_app_normalizes_mixed_case_app_name`, `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_app_appends_suffix_when_generated_name_taken_in_console`, `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_app_retries_with_suffix_on_region_side_duplicate`, `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_app_does_not_retry_explicit_k8s_app_on_duplicate`

### App Create K8s Name Duplicate

- Capability ID: `console.app.create-k8s-name-duplicate`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.app.create-k8s-name-duplicate]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_app_exposes_structured_k8s_app_duplicate_error`

### 删除应用及隐藏快照模板

- Capability ID: `console.app.delete`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.group_service._delete_app`
- 代码路径: `console/services/group_service.py`, `console/services/app_version_service.py`
- 测试路径: `console/tests/group_service_test.py::GroupServiceDeleteAppTestCase`

### Preserve applications when component deletion fails

- Capability ID: `console.app.delete-component-failure-guard`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.group_service.batch_delete_app_services`
- 代码路径: `console/services/group_service.py`
- 测试路径: `console/tests/group_service_test.py::GroupServiceDeleteComponentFailureGuardTestCase`

### 阻止无效的应用删除确认

- Capability ID: `console.app.delete-confirmation-guard`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_delete_app]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceDeleteAppTests.test_delete_app_rejects_invalid_confirmation_token`

### 共享完整应用删除编排

- Capability ID: `console.app.delete-shared-orchestration`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.application_delete_service.ApplicationDeleteService.delete_app`
- 代码路径: `console/services/application_delete_service.py`, `console/views/group.py`, `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_app_delete_parity_test.py::ApplicationDeleteServiceTests`

### 确认后删除应用

- Capability ID: `console.app.delete-with-confirmation`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_delete_app]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/group_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceDeleteAppTests.test_delete_app_requires_confirmation_then_delete`

### Delete applications with attached resources

- Capability ID: `console.app.delete-with-resources`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.group_service.delete_app_with_resources`
- 代码路径: `console/services/group_service.py`
- 测试路径: `console/tests/group_service_test.py::GroupServiceDeleteAppWithResourcesTestCase`

### 查看应用详情

- Capability ID: `console.app.detail`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_get_app_detail]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_app_detail_returns_status_and_counts`

### 生成应用导出元数据

- Capability ID: `console.app.export-metadata`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.app_import_and_export_service.AppExportService._AppExportService__get_app_metata`
- 代码路径: `console/services/app_import_and_export_service.py`
- 测试路径: `console/tests/app_import_and_export_service_test.py::AppExportServiceMetadataTestCase`

### 查看 YAML 应用校验结果

- Capability ID: `console.app.get-yaml-check-result`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_get_yaml_app_check_result]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/compose_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_yaml_app_check_result_returns_services`

### 从市场安装应用

- Capability ID: `console.app.install-from-market`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_install_app_by_market]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/market_app_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_install_app_by_market_calls_market_service`

### 查询团队应用列表

- Capability ID: `console.app.list-team-apps`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_get_team_apps]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/group_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_team_apps_returns_app_list`

### 查询应用监控区间数据

- Capability ID: `console.app.monitor-range`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_query_app_monitor_range]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_query_app_monitor_range_returns_stringified_series`

### 监控区间查询默认步长为 60 秒

- Capability ID: `console.app.monitor-range-default-step`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.query_app_monitor_range`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_query_app_monitor_range_defaults_step_to_60`

### 查询应用监控概览

- Capability ID: `console.app.monitor-summary`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_query_app_monitor]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_query_app_monitor_returns_monitor_items`

### 应用监控概览仅统计对外端口组件

- Capability ID: `console.app.monitor-summary-outer-only`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.query_app_monitor`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_query_app_monitor_filters_to_outer_services_when_requested`

### operate_app 重启映射到批量操作

- Capability ID: `console.app.restart-component-operation`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.app.restart-component-operation]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_operate_app_restart_calls_batch_action`

### 升级应用版本

- Capability ID: `console.app.upgrade`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_upgrade_app]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/upgrade_services.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_upgrade_app_calls_upgrade_service_and_returns_latest_items`

### 解析会话用户时不访问已废弃的 MIDDLEWARE_CLASSES

- Capability ID: `console.auth.get-user-no-legacy-middleware`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.auth.get_user`
- 代码路径: `console/services/auth/__init__.py`
- 测试路径: `console/tests/auth_get_user_test.py::GetUserNoLegacyMiddlewareTests.test_returns_user_without_touching_middleware_classes`, `console/tests/auth_get_user_test.py::GetUserNoLegacyMiddlewareTests.test_returns_anonymous_user_when_no_session`

### 重复构建环境变量统一更新

- Capability ID: `console.build-env.duplicate-update`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `dao_method`
- 业务入口: `console.repositories.app_config.TenantServiceEnvVarRepository.update_or_create_env_var`
- 代码路径: `console/repositories/app_config.py`
- 测试路径: `console/tests/app_config_test.py::TenantServiceEnvVarRepositoryTests.test_update_or_create_env_var_updates_all_duplicate_rows`, `console/tests/app_config_test.py::TenantServiceEnvVarRepositoryTests.test_update_or_create_env_var_creates_row_when_no_match_exists`

### Clear stale OAuth binding when switching to Git authentication

- Capability ID: `console.build-source.clear-oauth-on-explicit-git-switch`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `BuildSourceinfo.put and MCPQueryService.update_component_build_source`
- 代码路径: `console/services/mcp_query_service.py`, `console/views/app_overview.py`
- 测试路径: `console/tests/source_auth_switch_test.py::SourceAuthSwitchTests`

### 集群架构为空时构建源查询正常返回

- Capability ID: `console.build-source.empty-architectures`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.app_overview.BuildSourceinfo.get`
- 代码路径: `console/views/app_overview.py`
- 测试路径: `console/tests/buildsource_arch_test.py::BuildSourceArchTests`

### OAuth构建源更新保持Git类型并兼容普通源码

- Capability ID: `console.build-source.preserve-source-type`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.app_overview.BuildSourceinfo.put`
- 代码路径: `console/views/app_overview.py`
- 测试路径: `console/tests/buildsource_update_test.py::BuildSourceUpdateTests`

### 构建源更新使用单一事务边界

- Capability ID: `console.build-source.single-transaction-boundary`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.app_overview.BuildSourceinfo.put`
- 代码路径: `console/views/app_overview.py`
- 测试路径: `console/tests/buildsource_transaction_test.py::BuildSourceTransactionTests.test_build_source_update_uses_atomic_rollback_without_manual_savepoints`

### Atomic expiring cache increment

- Capability ID: `console.cache.atomic-increment`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.utils.cache.Cache.increment`
- 代码路径: `console/utils/cache.py`
- 测试路径: `console/tests/utils/cache_test.py::CacheAtomicIncrementTests`

### 内存缓存达到容量上限时拒绝或复用缓存槽位

- Capability ID: `console.cache.capacity-guard`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.cache.Cache._memory_set`
- 代码路径: `console/utils/cache.py`
- 测试路径: `console/tests/utils/cache_test.py::CacheMemoryTests.test_memory_cache_refuses_new_key_when_full_without_expired_entries`

### 在访问时清理已过期的内存缓存项

- Capability ID: `console.cache.expired-eviction`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.cache.Cache._memory_get`
- 代码路径: `console/utils/cache.py`
- 测试路径: `console/tests/utils/cache_test.py::CacheMemoryTests.test_memory_cache_evicts_expired_entry_on_get`

### 返回清理过期缓存时移除的条目数量

- Capability ID: `console.cache.expired-eviction-count`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.cache.Cache._remove_expired_key`
- 代码路径: `console/utils/cache.py`
- 测试路径: `console/tests/utils/cache_test.py::CacheMemoryTests.test_remove_expired_key_returns_removed_count`

### 在内存模式下于过期前返回缓存值

- Capability ID: `console.cache.memory-store-and-expire`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.cache.Cache.get`
- 代码路径: `console/utils/cache.py`
- 测试路径: `console/tests/utils/cache_test.py::CacheMemoryTests.test_memory_cache_returns_value_before_expiration`

### 启用 redis 时将缓存读写委托给 redis 后端

- Capability ID: `console.cache.redis-backend-read-write`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.cache.Cache.get`
- 代码路径: `console/utils/cache.py`
- 测试路径: `console/tests/utils/cache_test.py::CacheMemoryTests.test_cache_delegates_get_and_set_to_redis_backend`

### 根据环境配置初始化 redis 缓存客户端

- Capability ID: `console.cache.redis-client-config`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.cache.Cache.__init__`
- 代码路径: `console/utils/cache.py`
- 测试路径: `console/tests/utils/cache_test.py::CacheMemoryTests.test_cache_initializes_redis_client_from_env`

### 在存在 REDIS_HOST 时启用 redis 缓存模式

- Capability ID: `console.cache.redis-enabled-flag`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.cache.Cache.enable_redis`
- 代码路径: `console/utils/cache.py`
- 测试路径: `console/tests/utils/cache_test.py::CacheMemoryTests.test_enable_redis_follows_env`

### 吞掉 redis 读取异常并回落为空结果

- Capability ID: `console.cache.redis-read-error`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.cache.Cache._redis_get`
- 代码路径: `console/utils/cache.py`
- 测试路径: `console/tests/utils/cache_test.py::CacheMemoryTests.test_redis_get_swallow_exception`

### 吞掉 redis 写入异常且不打断调用方

- Capability ID: `console.cache.redis-write-error`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.cache.Cache._redis_set`
- 代码路径: `console/utils/cache.py`
- 测试路径: `console/tests/utils/cache_test.py::CacheMemoryTests.test_redis_set_swallow_exception`

### 即使内存缓存已满也允许更新已有缓存项

- Capability ID: `console.cache.update-existing-at-capacity`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.cache.Cache._memory_set`
- 代码路径: `console/utils/cache.py`
- 测试路径: `console/tests/utils/cache_test.py::CacheMemoryTests.test_memory_cache_updates_existing_key_when_full`

### Render valid CAPTCHA PNG with private session and no cache

- Capability ID: `console.captcha.rendering`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.captcha.captcha_code.CaptchaView.get`
- 代码路径: `console/captcha/captcha_code.py`
- 测试路径: `console/tests/jwt_token_view_test.py::CaptchaViewSecurityTests`

### 在证书有效性检查中拒绝已过期证书

- Capability ID: `console.cert.expired-reject`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.certutil.cert_is_effective`
- 代码路径: `console/utils/certutil.py`
- 测试路径: `console/tests/utils/certutil_test.py::CertUtilTests.test_cert_is_effective_rejects_expired_cert`

### 在证书校验中拒绝无效私钥

- Capability ID: `console.cert.invalid-private-key`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.certutil.cert_is_effective`
- 代码路径: `console/utils/certutil.py`
- 测试路径: `console/tests/utils/certutil_test.py::CertUtilTests.test_cert_is_effective_rejects_invalid_private_key`

### Match equivalent private key encodings and reject public-only input

- Capability ID: `console.cert.key-format-compatibility`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.certutil.cert_is_effective`
- 代码路径: `console/utils/certutil.py`
- 测试路径: `console/tests/utils/certutil_test.py::CertUtilTests.test_cert_is_effective_matches_equivalent_private_key_encodings`, `console/tests/utils/certutil_test.py::CertUtilTests.test_cert_is_effective_rejects_a_public_key_without_private_material`

### 校验证书与私钥是否匹配且有效

- Capability ID: `console.cert.key-match`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.certutil.cert_is_effective`
- 代码路径: `console/utils/certutil.py`
- 测试路径: `console/tests/utils/certutil_test.py::CertUtilTests.test_cert_is_effective`

### 从扩展字符串中解析证书的 SAN 域名与 IP

- Capability ID: `console.cert.san-parse`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.certutil.parse_subject_alt_names`
- 代码路径: `console/utils/certutil.py`
- 测试路径: `console/tests/utils/certutil_test.py::CertUtilTests.test_parse_subject_alt_names`

### 汇总证书 SAN、签发方与过期信息

- Capability ID: `console.cert.summary`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.certutil.analyze_cert`
- 代码路径: `console/utils/certutil.py`
- 测试路径: `console/tests/utils/certutil_test.py::CertUtilTests.test_analyze_cert`

### 将证书 UTC 时间戳转换为本地时间字符串

- Capability ID: `console.cert.utc-to-local`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.certutil.utc2local`
- 代码路径: `console/utils/certutil.py`
- 测试路径: `console/tests/utils/certutil_test.py::CertUtilTests.test_utc2local`

### 云端市场临时模板安装与升级引用保护

- Capability ID: `console.cleanup.cloud-template-reference`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.cleanup_retirement.lock_template_use`
- 代码路径: `console/services/cleanup_retirement.py`, `console/services/market_app_service.py`, `console/services/market_app/app_upgrade.py`, `console/services/platform_plugin_service.py`
- 测试路径: `console/tests/cleanup_retirement_test.py::RetirementGuardTests.test_cloud_template_use_does_not_require_local_market_rows`, `console/tests/market_app_service_test.py::MarketAppServiceTelemetryTests.test_cloud_install_protects_transient_template_without_local_market_row`, `console/tests/cleanup_installation_test.py::CleanupInstallationLifecycleTests.test_upgrade_configures_before_replacing_pods`, `console/tests/platform_plugin_first_deploy_test.py::PlatformPluginFirstDeployTrackingTests.test_install_platform_plugin_reports_first_deploy_tracking`

### 协调签名绑定范围与原始请求

- Capability ID: `console.cleanup.coordination-signature`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.cleanup_core_bridge.verify_core_request`
- 代码路径: `console/services/cleanup_core_bridge.py`
- 测试路径: `console/tests/cleanup_core_bridge_test.py::CleanupCoreBridgeTests.test_signature_binds_scope_path_time_and_exact_body`

### 协调请求严格校验证书且不自动重放

- Capability ID: `console.cleanup.coordination-upstream`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `www.apiclient.regionapi.RegionInvokeApi.cleanup_proxy_request`
- 代码路径: `www/apiclient/regionapi.py`
- 测试路径: `console/tests/cleanup_core_bridge_test.py::CleanupCoreForwardingTests.test_forwarder_uses_verified_tls_without_retries_or_caller_headers`

### 仅转发安装实例签名的协调请求

- Capability ID: `console.cleanup.coordination-view`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.cleanup_core_bridge.CleanupCoreBridgeView.post`
- 代码路径: `console/views/cleanup_core_bridge.py`, `console/urls/cleanup_inventory.py`
- 测试路径: `console/tests/cleanup_core_bridge_test.py::CleanupCoreForwardingTests.test_view_rejects_browser_credentials_and_forwards_only_signed_envelopes`

### Independent scoped system coordination identity

- Capability ID: `console.cleanup.system-coordination-key`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `service_method`
- 业务入口: `resolve_system_coordination_key`
- 代码路径: `console/services/cleanup_system_coordination.py`
- 测试路径: `console/tests/cleanup_system_coordination_test.py`

### Fail closed on missing system identity only for enabled coordinator upgrades

- Capability ID: `console.cleanup.system-coordination-upgrade-preflight`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.cleanup_system_coordination.preflight_system_coordination`
- 代码路径: `console/services/cleanup_system_coordination.py`
- 测试路径: `console/tests/cleanup_system_coordination_test.py::SystemCoordinationKeyTests.test_upgrade_preflight_skips_identity_only_when_not_enabled`, `console/tests/cleanup_system_coordination_test.py::SystemCoordinationKeyTests.test_upgrade_preflight_checks_scoped_projected_identity_without_returning_key`, `console/tests/cleanup_system_coordination_test.py::SystemCoordinationKeyTests.test_upgrade_preflight_rejects_missing_and_invalid_identity_with_safe_steps`, `console/tests/cleanup_system_coordination_test.py::SystemCoordinationKeyTests.test_upgrade_preflight_redacts_repository_failure`, `console/tests/cleanup_system_coordination_test.py::SystemCoordinationKeyTests.test_upgrade_preflight_requires_explicit_trusted_enablement`

### Validate enterprise ownership and exact Core receipt for upload chunk retirement

- Capability ID: `console.cleanup.upload-chunk-retirement-bridge`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `retire_upload_chunks`
- 代码路径: `console/services/cleanup_retirement.py`, `console/views/cleanup_retirement.py`, `www/apiclient/regionapi.py`
- 测试路径: `console/tests/cleanup_retirement_test.py::RetirementGuardTests.test_upload_chunk_retirement_is_enterprise_scoped_and_checks_exact_core_receipt`, `console/tests/cleanup_retirement_test.py::RetirementGuardTests.test_region_client_uses_only_fixed_upload_delete_path`

### Protect upload packages referenced by current regional component sources

- Capability ID: `console.cleanup.upload-current-source-references`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `current_package_reference_events`
- 代码路径: `console/services/cleanup_upload_inventory.py`, `console/views/cleanup_inventory.py`
- 测试路径: `console/tests/cleanup_upload_inventory_test.py::UploadInventoryTests.test_current_component_package_paths_add_positive_protection_only`, `console/tests/cleanup_upload_inventory_test.py::UploadInventoryTests.test_current_reference_query_is_region_scoped_and_bounded`

### Derive upload event inventory from enterprise and region ownership

- Capability ID: `console.cleanup.upload-inventory-scope`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `GET cleanup inventory kind=uploads`
- 代码路径: `console/views/cleanup_inventory.py`, `www/apiclient/regionapi.py`
- 测试路径: `console/tests/cleanup_upload_inventory_test.py::UploadInventoryTests.test_console_derives_event_scope_from_enterprise_and_region`

### Keep package and chunk sizes separate without counting events twice

- Capability ID: `console.cleanup.upload-package-size-projection`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `upload_resources`
- 代码路径: `console/services/cleanup_upload_inventory.py`
- 测试路径: `console/tests/cleanup_upload_inventory_test.py::UploadInventoryTests.test_package_size_is_separate_from_chunks_and_event_is_unique`

### Preserve actual upload sizes without granting deletion

- Capability ID: `console.cleanup.upload-size-projection`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `upload_resources`
- 代码路径: `console/services/cleanup_upload_inventory.py`
- 测试路径: `console/tests/cleanup_upload_inventory_test.py::UploadInventoryTests.test_actual_size_and_unavailable_measurements_remain_distinct`

### Announce only verified Console Pod identity through the private Region client

- Capability ID: `console.cleanup.writer-runtime-announcement`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.cleanup_writer_registration.announce_console_writer`
- 代码路径: `console/services/cleanup_writer_registration.py`, `console/views/cleanup_inventory.py`, `www/apiclient/regionapi.py`
- 测试路径: `console/tests/cleanup_writer_registration_test.py`

### Console uses prepared API CNB inventory and selected image evidence

- Capability ID: `console.cnb-build.api-authority`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.service_services.BaseService._get_cnb_version_policy`
- 代码路径: `console/services/service_services.py`, `console/utils/cnb_build.py`, `console/views/app_overview.py`
- 测试路径: `console/tests/cnb_authoritative_runtime_test.py::CNBAPIAuthorityTests`, `console/tests/buildsource_info_test.py::BuildSourceInfoServiceTests.test_slug_build_info_does_not_depend_on_cnb_readiness`

### Pass CNB component architecture through the existing language endpoint

- Capability ID: `console.cnb-build.architecture-transport`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `www.apiclient.regionapi.RegionInvokeApi.get_lang_version`
- 代码路径: `console/services/region_lang_version.py`, `www/apiclient/regionapi.py`
- 测试路径: `console/tests/cnb_authoritative_runtime_test.py::CNBAPIAuthorityTests.test_region_language_helper_passes_target_architecture_to_existing_endpoint`, `console/tests/cnb_authoritative_runtime_test.py::CNBAPIAuthorityTests.test_region_http_client_encodes_optional_architecture`

### 根据构建参数自动设置 CNB 构建类型

- Capability ID: `console.cnb-build.auto-set-build-type`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.cnb_build.has_cnb_build_params`
- 代码路径: `console/utils/cnb_build.py`
- 测试路径: `console/tests/cnb_build_test.py::BuildTypeAutoSetTestCase.test_auto_set_build_type_cnb_for_node_language`

### 识别 CNB 构建参数

- Capability ID: `console.cnb-build.detect-build-params`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.cnb_build.has_cnb_build_params`
- 代码路径: `console/utils/cnb_build.py`
- 测试路径: `console/tests/cnb_build_test.py::CNBParamsDetectionTestCase.test_node_language_detects_cnb_params`, `console/tests/cnb_build_test.py::CNBParamsDetectionTestCase.test_non_cnb_language_ignores_stale_cnb_params`, `console/tests/cnb_build_test.py::CNBParamsDetectionTestCase.test_empty_build_env_dict_has_no_cnb_params`, `console/tests/cnb_build_test.py::CNBParamsDetectionTestCase.test_each_supported_cnb_param_is_detected_for_node_language`

### 识别支持 CNB 的构建语言

- Capability ID: `console.cnb-build.detect-supported-language`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.cnb_build.is_cnb_language`
- 代码路径: `console/utils/cnb_build.py`
- 测试路径: `console/tests/cnb_build_test.py::CNBLanguageDetectionTestCase.test_nodejs_language_is_cnb`, `console/tests/cnb_build_test.py::CNBLanguageDetectionTestCase.test_static_language_is_cnb`

### 生成框架输出目录约定

- Capability ID: `console.cnb-build.framework-output-contract`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.cnb_build.extract_cnb_envs_from_runtime_info`
- 代码路径: `console/utils/cnb_build.py`
- 测试路径: `console/tests/cnb_build_test.py::RuntimeInfoExtractTestCase.test_extract_known_framework_output_dir_examples`

### 根据运行时识别结果生成 CNB 环境变量

- Capability ID: `console.cnb-build.generate-runtime-envs`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.cnb_build.extract_cnb_envs_from_runtime_info`
- 代码路径: `console/utils/cnb_build.py`
- 测试路径: `console/tests/cnb_build_test.py::RuntimeInfoExtractTestCase.test_extract_nodejs_cnb_envs_from_runtime_info`, `console/tests/cnb_build_test.py::RuntimeInfoExtractTestCase.test_extract_static_framework_contract`

### 忽略不支持语言的 CNB 运行时信息

- Capability ID: `console.cnb-build.ignore-unsupported-runtime-info`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.cnb_build.extract_cnb_envs_from_runtime_info`
- 代码路径: `console/utils/cnb_build.py`
- 测试路径: `console/tests/cnb_build_test.py::RuntimeInfoExtractTestCase.test_java_runtime_info_does_not_generate_cnb_envs`, `console/tests/cnb_build_test.py::RuntimeInfoExtractTestCase.test_static_runtime_info_without_framework_has_no_extra_cnb_envs`

### 对不支持语言不自动设置 CNB 构建类型

- Capability ID: `console.cnb-build.keep-non-cnb-build-type`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.cnb_build.has_cnb_build_params`
- 代码路径: `console/utils/cnb_build.py`
- 测试路径: `console/tests/cnb_build_test.py::BuildTypeAutoSetTestCase.test_do_not_auto_set_build_type_for_java_language`

### 保留支持语言的 CNB 环境变量

- Capability ID: `console.cnb-build.preserve-supported-envs`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.cnb_build.sanitize_build_env_dict_for_language`
- 代码路径: `console/utils/cnb_build.py`
- 测试路径: `console/tests/cnb_build_test.py::BuildEnvSanitizeTestCase.test_node_build_envs_preserve_cnb_markers`, `console/tests/cnb_build_test.py::BuildEnvSanitizeTestCase.test_static_build_envs_preserve_cnb_markers`, `console/tests/cnb_build_test.py::BuildEnvSanitizeTestCase.test_node_build_envs_preserve_common_mirror_fields`, `console/tests/cnb_build_test.py::BuildEnvSanitizeTestCase.test_node_build_envs_preserve_known_node_versions`

### 拒绝不支持 CNB 的构建语言

- Capability ID: `console.cnb-build.reject-unsupported-language`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.cnb_build.is_cnb_language`
- 代码路径: `console/utils/cnb_build.py`
- 测试路径: `console/tests/cnb_build_test.py::CNBLanguageDetectionTestCase.test_java_language_is_not_cnb`, `console/tests/cnb_build_test.py::CNBLanguageDetectionTestCase.test_dockerfile_node_language_is_not_cnb`

### 清理非支持语言中的陈旧 CNB 环境变量

- Capability ID: `console.cnb-build.sanitize-unsupported-envs`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.cnb_build.sanitize_build_env_dict_for_language`
- 代码路径: `console/utils/cnb_build.py`
- 测试路径: `console/tests/cnb_build_test.py::BuildEnvSanitizeTestCase.test_java_build_envs_strip_stale_cnb_markers`, `console/tests/cnb_build_test.py::BuildEnvSanitizeTestCase.test_java_build_envs_strip_runtime_aliases_used_by_builder`, `console/tests/cnb_build_test.py::BuildEnvSanitizeTestCase.test_non_cnb_languages_strip_stale_cnb_markers`

### 纯静态项目保存及构建不依赖 Node 运行时版本

- Capability ID: `console.cnb-build.static-runtime-independent`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.cnb_build.reconcile_cnb_runtime_envs`
- 代码路径: `console/utils/cnb_build.py`, `console/services/service_services.py`
- 测试路径: `console/tests/cnb_default_consistency_test.py::CNBStaticRuntimeTests`, `console/tests/cnb_default_entrypoints_test.py::CNBDefaultEntrypointTests.test_static_build_submission_does_not_persist_a_node_runtime`

### Preserve verified CNB architecture capabilities and component target

- Capability ID: `console.cnb.architecture-policy`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.cnb_build.build_cnb_version_policy`
- 代码路径: `console/utils/cnb_build.py`, `console/services/service_services.py`
- 测试路径: `console/tests/cnb_architecture_policy_test.py::CNBArchitecturePolicyTests`, `console/tests/buildsource_info_test.py::BuildSourceInfoServiceTests.test_service_architecture_is_attached_to_region_cnb_capability`

### 处理代码仓库 Webhook 空提交消息

- Capability ID: `console.code-webhook.null-commit-message`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `package_function`
- 业务入口: `console.views.webhook.commit_message_matches_deploy_keyword`
- 代码路径: `console/views/webhook.py`
- 测试路径: `console/tests/webhook_test.py::ImageWebhookPayloadTestCase.test_null_commit_message_does_not_match_deploy_keyword`

### 未分组组件仍可执行批量操作

- Capability ID: `console.component-batch-action.missing-app`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.app_manage.BatchActionView.post`
- 代码路径: `console/views/app_manage.py`
- 测试路径: `console/tests/batch_action_view_test.py::BatchActionViewTestCase.test_post_keeps_batch_action_successful_when_component_has_no_app`

### 组件构建失败响应可序列化

- Capability ID: `console.component-build.serializable-failure-response`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.app_create.app_build.AppBuild.post`
- 代码路径: `console/views/app_create/app_build.py`
- 测试路径: `console/tests/app_build_first_deploy_test.py::AppBuildFirstDeployTrackingTests.test_app_build_serializes_unexpected_deploy_error_message`

### 组件检测重复端口按预期处理

- Capability ID: `console.component-check.duplicate-port-noise`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app_check_service.AppCheckService.update_service_check_info`
- 代码路径: `console/services/app_check_service.py`
- 测试路径: `console/tests/app_check_service_build_strategy_test.py::AppCheckServiceBuildStrategyTests.test_update_service_check_info_logs_duplicate_detected_port_as_info`

### 幂等保存组件删除记录

- Capability ID: `console.component-delete.idempotent-record`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `dao_method`
- 业务入口: `console.repositories.app.TenantServiceDeleteRepository.create_delete_service`
- 代码路径: `console/repositories/app.py`
- 测试路径: `console/tests/app_manage_test.py::AppManageDeleteRecordIdempotencyTests.test_create_delete_service_updates_existing_record_for_repeated_delete`

### 删除缺少应用关系的组件

- Capability ID: `console.component-delete.missing-app-relation`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app_actions.app_manage.AppManageService.get_app_by_service`
- 代码路径: `console/services/app_actions/app_manage.py`
- 测试路径: `console/tests/app_manage_test.py::AppManageDeleteRecordIdempotencyTests.test_get_app_by_service_returns_none_when_group_relation_is_missing`

### 正常删除目标组件且保留旧回收历史

- Capability ID: `console.component-delete.normal-without-recycle`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app_actions.app_manage.AppManageService.delete`
- 代码路径: `console/services/app_actions/app_manage.py`
- 测试路径: `console/tests/component_delete_semantics_test.py::NormalComponentDeletionTests`

### 区域删除参数不写入数据库记录

- Capability ID: `console.component-delete.region-payload-isolation`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app_actions.app_manage.AppManageService._build_delete_record_data`
- 代码路径: `console/services/app_actions/app_manage.py`
- 测试路径: `console/tests/app_manage_test.py::AppManageDeleteRecordIdempotencyTests.test_delete_record_payload_excludes_region_only_fields_for_incomplete_service`

### 移除回收入口并保留虚拟机快照恢复路由

- Capability ID: `console.component-delete.removed-recycle-http`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `/console/teams/{team}/recycle-bin`
- 代码路径: `console/urls/__init__.py`
- 测试路径: `console/tests/component_delete_semantics_test.py::RemovedRecycleEndpointTests`

### 未完成组件删除跳过回收记录并保留清理

- Capability ID: `console.component-delete.skip-incomplete-backup`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app_actions.app_manage.AppManageService._truncate_service`
- 代码路径: `console/services/app_actions/app_manage.py`
- 测试路径: `console/tests/app_manage_test.py::AppManageIncompleteVMCleanupTests.test_incomplete_cleanup_skips_backup_and_removes_component_relations`, `console/tests/app_manage_test.py::AppManageIncompleteVMCleanupTests.test_complete_cleanup_preserves_backup_and_transient_lock_retry`

### 删除不存在的环境变量时返回受控 404

- Capability ID: `console.component-env.delete-missing-404`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app_config.env_service.AppEnvVarService.delete_env_by_env_id`
- 代码路径: `console/repositories/app_config.py`, `console/services/app_config/env_service.py`, `console/views/app_config/app_env.py`
- 测试路径: `console/tests/app_env_service_test.py::TenantServiceEnvVarRepositoryUpdateTestCase.test_404_lookup_rejects_non_numeric_environment_id_before_querying`, `console/tests/app_env_service_test.py::AppEnvVarServiceUpdateTestCase.test_delete_env_by_env_id_uses_404_aware_lookup_and_returns_deleted_env`

### 持久化前校验环境变量字段长度

- Capability ID: `console.component-env.field-length-validation`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app_config.env_service.AppEnvVarService.add_service_env_var`
- 代码路径: `console/services/app_config/env_service.py`
- 测试路径: `console/tests/app_env_service_test.py::AppEnvVarServiceUpdateTestCase.test_add_env_rejects_overlong_description_before_region_or_database_write`

### 回收站原虚拟机恢复与安全删除

- Capability ID: `console.component-recycle.original-vm-recovery`
- 状态: `retired`
- 测试类型: `integration`
- 接口类型: `view_endpoint`
- 业务入口: `/console/teams/{team}/recycle-bin`
- 代码路径: `console/services/component_recycle.py`, `console/views/component_recycle.py`, `console/services/app_actions/app_manage.py`, `www/apiclient/regionapi.py`
- 测试路径: `console/tests/component_recycle_recovery_test.py::ComponentRecycleRecoveryTests`

### DaemonSet 组件类型支持

- Capability ID: `console.component-type.daemonset`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.enum.component_enum.ComponentType`
- 代码路径: `console/enum/component_enum.py`, `console/services/app_actions/app_manage.py`
- 测试路径: `console/tests/app_manage_test.py::ComponentDaemonSetSupportTests.test_daemonset_component_type_is_supported`, `console/tests/app_manage_test.py::ComponentDaemonSetSupportTests.test_extend_method_name_supports_daemonset`, `console/tests/app_manage_test.py::ComponentDaemonSetSupportTests.test_change_service_type_blocks_daemonset_transition`

### manage_component_autoscaler 在调用服务前拒绝不完整指标

- Capability ID: `console.component.autoscaler-invalid-metrics`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.component.autoscaler-invalid-metrics]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_manage_component_autoscaler_create_rejects_incomplete_metric_before_service_call`

### 查看组件伸缩概览

- Capability ID: `console.component.autoscaler-summary`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_manage_component_autoscaler]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/autoscaler_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_manage_component_autoscaler_summary_returns_rules_and_records`

### 检测成功后构建组件

- Capability ID: `console.component.build`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_build_component]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/app_actions/app_manage.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_build_component_builds_checked_component`

### Component Build Component Schema

- Capability ID: `console.component.build-component-schema`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.component.build-component-schema]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_build_component_tool_schema_exposes_build_info_guidance`

### Component Build Env Preserve Source Build State

- Capability ID: `console.component.build-env-preserve-source-build-state`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.component.build-env-preserve-source-build-state]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_manage_component_envs_replace_build_envs_preserves_source_build_state`

### Component Build Logs

- Capability ID: `console.component.build-logs`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.component.build-logs]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_component_build_logs_returns_event_log_items`

### Component Build Source Get

- Capability ID: `console.component.build-source-get`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.component.build-source-get]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_component_build_source_returns_sanitized_summary`

### Component Build Source Update

- Capability ID: `console.component.build-source-update`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.component.build-source-update]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_update_component_build_source_updates_source_code_fields`

### 构建源更新保留/设置镜像启动命令

- Capability ID: `console.component.build-source-update-image-cmd`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.component.build-source-update-image-cmd]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_update_component_build_source_keeps_cmd_when_omitted_on_image_update`, `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_update_component_build_source_sets_cmd_and_syncs_docker_cmd`

### 修改组件镜像

- Capability ID: `console.component.change-image`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_change_component_image]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/app.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_change_component_image_updates_service_fields`

### 获取组件构建检测结果

- Capability ID: `console.component.check-result`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_get_component_check_result]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/app_check_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_component_check_result_saves_detection_result`

### 启动组件检测

- Capability ID: `console.component.check-start`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_check_component]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/app_check_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_check_component_starts_check_flow`

### 创建组件连接环境变量

- Capability ID: `console.component.connection-env-create`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_manage_component_connection_envs#create]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/app_config/env_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_manage_component_connection_envs_create_uses_outer_scope`

### 查看组件连接环境变量

- Capability ID: `console.component.connection-env-summary`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_manage_component_connection_envs#summary]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/app_config/env_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_manage_component_connection_envs_summary_returns_outer_envs`

### 从镜像创建组件

- Capability ID: `console.component.create-from-image`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_create_component]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/app.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_component_calls_console_services`

### 通过镜像入口创建组件

- Capability ID: `console.component.create-from-image-direct`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.create_component_from_image`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_component_from_image_uses_existing_image_flow`

### 从制品包创建组件

- Capability ID: `console.component.create-from-package`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.package_component_service.auto_create_component`
- 代码路径: `console/services/package_component_service.py`
- 测试路径: `console/tests/package_component_service_test.py::PackageComponentServiceTests`

### 通过上传制品包创建组件

- Capability ID: `console.component.create-from-package-upload`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.create_component_from_package`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_component_from_package_calls_aggregated_package_service`

### 从源码创建组件

- Capability ID: `console.component.create-from-source`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.source_component_service.auto_create_component`
- 代码路径: `console/services/source_component_service.py`
- 测试路径: `console/tests/source_component_service_test.py::SourceComponentServiceTests`

### 通过通用 Git 源码创建组件

- Capability ID: `console.component.create-from-source-generic-git`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.create_component_from_source`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_component_from_source_allows_generic_git_code_from`

### 通过引导式源码配置创建组件

- Capability ID: `console.component.create-from-source-guided`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.create_component_from_source`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_component_from_source_calls_aggregated_source_service`

### Component Create From Source Prefer Dockerfile

- Capability ID: `console.component.create-from-source-prefer-dockerfile`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.component.create-from-source-prefer-dockerfile]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_component_from_source_passes_prefer_dockerfile_flag`

### 组件创建工具暴露默认资源规格指引

- Capability ID: `console.component.default-resource-spec`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.list_tools[console.component.default-resource-spec]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_component_creation_tools_expose_default_resource_guidance`

### 删除组件

- Capability ID: `console.component.delete`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_delete_component]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/app_actions/app_manage.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_delete_component_calls_app_manage_delete`

### 删除组件返回结构化依赖冲突原因

- Capability ID: `console.component.delete-dependency-conflict`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_delete_component#conflict]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/app_actions/app_manage.py`
- 测试路径: `console/tests/mcp_query_error_contract_test.py::MCPComponentContextErrorTests.test_delete_component_dependency_conflict_returns_structured_reason`, `console/tests/mcp_query_error_contract_test.py::MCPComponentContextErrorTests.test_delete_component_running_conflict_is_non_retryable`

### 添加组件依赖

- Capability ID: `console.component.dependency-add`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_manage_component_dependency#add]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/app_config/app_relation_service.py`
- 测试路径: `console/tests/mcp_query_dependency_ops_test.py::MCPQueryDependencyOpsTests.test_add_single_dependency_success`, `console/tests/mcp_query_dependency_ops_test.py::MCPQueryDependencyOpsTests.test_add_single_dependency_requires_open_inner`

### 批量添加组件依赖

- Capability ID: `console.component.dependency-add-batch`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_manage_component_dependency#add-batch]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/app_config/app_relation_service.py`
- 测试路径: `console/tests/mcp_query_dependency_ops_test.py::MCPQueryDependencyOpsTests.test_add_batch_dependencies_success`

### 添加反向组件依赖

- Capability ID: `console.component.dependency-add-reverse`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_manage_component_dependency#add_reverse]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/app_config/app_relation_service.py`
- 测试路径: `console/tests/mcp_query_dependency_ops_test.py::MCPQueryDependencyOpsTests.test_add_reverse_dependencies_success`

### 删除组件依赖

- Capability ID: `console.component.dependency-delete`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_manage_component_dependency#delete]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/app_config/app_relation_service.py`
- 测试路径: `console/tests/mcp_query_dependency_ops_test.py::MCPQueryDependencyOpsTests.test_delete_dependency_success`

### 查看组件依赖概览

- Capability ID: `console.component.dependency-summary`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_manage_component_dependency]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/app_config/app_relation_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_manage_component_dependency_summary_returns_dependency_snapshot`

### 查询组件详情

- Capability ID: `console.component.detail`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_get_component_detail]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/app_actions/app_manage.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_component_detail_returns_status_and_access_infos`

### 批量保存组件环境变量时拦截无效参数

- Capability ID: `console.component.env-batch-guard`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.update_component_envs`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_update_component_envs_rejects_invalid_payload`

### 批量保存组件环境变量

- Capability ID: `console.component.env-batch-save`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.update_component_envs`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_update_component_envs_calls_env_service`

### 创建组件环境变量

- Capability ID: `console.component.env-create`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_manage_component_envs#create]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/app_config/env_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_manage_component_envs_create_defaults_scope_to_inner`

### 将环境变量作用域默认归一为内网

- Capability ID: `console.component.env-scope-default`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service._normalize_env_scope`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_normalize_env_scope_defaults_to_inner`

### 查看组件环境变量概览

- Capability ID: `console.component.env-summary`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_manage_component_envs]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/app_config/env_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_manage_component_envs_summary_returns_env_snapshots`

### 批量更新组件环境变量

- Capability ID: `console.component.env-update`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_manage_component_envs#upsert]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/app_config/env_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_manage_component_envs_upsert_only_uses_inner_envs`

### Component Env Upsert Single Item

- Capability ID: `console.component.env-upsert-single-item`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.component.env-upsert-single-item]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_manage_component_envs_upsert_accepts_single_item_shape`

### 查询组件事件

- Capability ID: `console.component.events`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_get_component_events]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/app_actions/app_log.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_component_events_returns_paginated_events`

### 按组件版本覆盖保存伸缩规则配置

- Capability ID: `console.component.extend-method-upsert`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.repositories.app_config.ServiceExtendRepository`
- 代码路径: `console/repositories/app_config.py`
- 测试路径: `console/tests/app_config_test.py::ServiceExtendRepositoryTests.test_create_extend_method_replaces_existing_version_record`, `console/tests/app_config_test.py::ServiceExtendRepositoryTests.test_get_extend_method_by_service_uses_latest_record`, `console/tests/app_config_test.py::ServiceExtendRepositoryTests.test_bulk_create_or_update_replaces_existing_version_records_by_business_key`

### 水平伸缩组件

- Capability ID: `console.component.horizontal-scale`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_horizontal_scale_component]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/app_actions/app_manage.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_horizontal_scale_component_calls_app_manage_service`

### 只读兼容已有回收历史记录

- Capability ID: `console.component.legacy-recycle-records`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `dao_method`
- 业务入口: `console.repositories.app.ServiceRecycleBinRepository.get_team_trash_services`
- 代码路径: `console/models/main.py`, `console/repositories/app.py`
- 测试路径: `console/tests/service_recycle_fields_test.py::LegacyRecycleRecordReadTests`

### 查看应用组件列表

- Capability ID: `console.component.list`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_query_components]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_query_components_uses_existing_service_repo_method`

### 查看组件日志

- Capability ID: `console.component.logs`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_get_component_logs]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_component_logs_returns_component_logs`

### 兼容控制台风格实例结构读取日志

- Capability ID: `console.component.logs-console-shape`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.get_component_logs console pod shape fallback`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_component_logs_service_supports_console_style_pod_shape`

### 按指定容器读取组件日志

- Capability ID: `console.component.logs-container`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.get_component_logs[action=container]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_component_logs_returns_container_logs`

### 读取组件日志时自动回退到实例容器

- Capability ID: `console.component.logs-fallback`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.get_component_logs fallback selection`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_component_logs_service_falls_back_to_first_pod_container`

### 无运行实例时拒绝查询组件日志

- Capability ID: `console.component.logs-no-instance`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.get_component_logs`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_component_logs_rejects_when_no_runtime_instance_found`

### 解析组件日志 SSE 数据

- Capability ID: `console.component.logs-parse-sse`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service._parse_component_log_line`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_parse_component_log_line_handles_sse_prefix`

### Reject empty or malformed component mount requests

- Capability ID: `console.component.mount-request-validation`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `POST /console/teams/{tenantName}/apps/{serviceAlias}/mnt`
- 代码路径: `console/views/app_config/app_mnt.py`
- 测试路径: `console/tests/app_mnt_consistency_test.py::AppMntViewConsistencyTests::test_post_rejects_empty_mount_list`, `console/tests/app_mnt_consistency_test.py::AppMntViewConsistencyTests::test_post_rejects_mount_without_volume_id`, `console/tests/app_mnt_consistency_test.py::AppMntViewConsistencyTests::test_post_rejects_malformed_mount_json`

### 规范化组件操作别名

- Capability ID: `console.component.operation-aliases`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service._normalize_component_operation`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_normalize_component_operation_aliases`

### Component Pods

- Capability ID: `console.component.pods`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.component.pods]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_component_pods_returns_normalized_runtime_instances`

### Component Port Add Invalid Alias

- Capability ID: `console.component.port-add-invalid-alias`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.component.port-add-invalid-alias]`
- 代码路径: `console/services/mcp_query_service.py`, `console/views/app_config/app_port.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_handle_component_ports_add_exposes_structured_alias_validation`, `console/tests/http_port_tcp_exposure_test.py::HTTPPortTCPExposureTests.test_add_invalid_alias_returns_400_before_port_lookup`

### manage_component_ports 批量新增委托给批量服务

- Capability ID: `console.component.port-batch-add`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.component.port-batch-add]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_manage_component_ports_batch_add_delegates_to_batch_service`

### manage_component_ports 批量开启内网端口只加载一次上下文

- Capability ID: `console.component.port-batch-enable-inner`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.component.port-batch-enable-inner]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_manage_component_ports_batch_enable_inner_loads_context_once`

### manage_component_ports 批量开启外网端口接受整数项

- Capability ID: `console.component.port-batch-enable-outer`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.component.port-batch-enable-outer]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_manage_component_ports_batch_enable_outer_accepts_integer_items`

### manage_component_ports 批量修改协议时归一化每一项

- Capability ID: `console.component.port-batch-protocol`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_manage_component_ports#update_protocol]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_manage_component_ports_batch_update_protocol_passes_each_normalized_protocol`

### 查询不存在的组件端口时返回 404

- Capability ID: `console.component.port-detail-not-found`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `GET /console/teams/{tenantName}/apps/{serviceAlias}/ports/{port}`
- 代码路径: `console/views/app_config/app_port.py`
- 测试路径: `console/tests/http_port_tcp_exposure_test.py::HTTPPortTCPExposureTests.test_get_missing_port_returns_404_before_loading_variables`

### 查询组件端口列表

- Capability ID: `console.component.port-list`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_handle_component_ports#list]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/app_config/port_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_handle_component_ports_list_returns_ports`

### 开放组件内网端口

- Capability ID: `console.component.port-open-inner`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_manage_component_ports#enable_inner]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_manage_component_ports_enable_inner_maps_to_open_inner`

### 仅开放组件公网端口

- Capability ID: `console.component.port-open-outer-only`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_manage_component_ports#enable_outer_only]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_manage_component_ports_enable_outer_only_maps_to_only_open_outer`

### 打开组件公网端口

- Capability ID: `console.component.port-open-public`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_handle_component_ports]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/app_config/port_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_handle_component_ports_alias_action_maps_to_standard_action`

### 组件端口操作错误提示

- Capability ID: `console.component.port-operation-errors`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app_config.port_service.AppPortService.manage_port`
- 代码路径: `console/services/app_config/port_service.py`
- 测试路径: `console/tests/port_service_delete_test.py::PortServiceDeleteTests::test_open_outer_protocol_mismatch_explains_how_to_resynchronize_inner_service`, `console/tests/port_service_delete_test.py::PortServiceDeleteTests::test_port_toggle_region_errors_use_action_specific_messages`, `console/tests/port_service_delete_test.py::PortServiceDeleteTests::test_port_toggle_region_errors_translate_common_recovery_cases`, `console/tests/port_service_delete_test.py::PortServiceDeleteTests::test_open_outer_http_default_route_failure_uses_user_facing_message`, `console/tests/port_service_delete_test.py::PortServiceDeleteTests::test_port_toggle_translates_unfriendly_service_errors`, `console/tests/port_service_delete_test.py::PortServiceDeleteTests::test_port_toggle_preserves_existing_actionable_service_errors`

### 组件端口路径非法值返回客户端错误

- Capability ID: `console.component.port-path-validation`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.app_config.app_port.AppPortManageView`
- 代码路径: `console/views/app_config/app_port.py`
- 测试路径: `console/tests/app_port_path_validation_test.py::AppPortPathValidationTests`

### 归一化组件端口协议参数

- Capability ID: `console.component.port-protocol-normalize`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_manage_component_ports#update_protocol]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_manage_component_ports_update_protocol_normalizes_protocol`

### 调用服务前拦截非法组件端口协议

- Capability ID: `console.component.port-protocol-validation`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_manage_component_ports#update_protocol]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_manage_component_ports_update_protocol_rejects_invalid_protocol_before_service_call`

### 查看组件端口概览

- Capability ID: `console.component.port-summary`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_manage_component_ports]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_manage_component_ports_summary_delegates_to_port_handler`

### 记录组件端口开关事件

- Capability ID: `console.component.port-toggle-events`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app_config.port_service.AppPortService.manage_port`
- 代码路径: `console/services/app_config/port_service.py`
- 测试路径: `console/tests/port_service_delete_test.py::PortServiceDeleteTests::test_open_outer_port_synchronizes_region_component_event`, `console/tests/port_service_delete_test.py::PortServiceDeleteTests::test_close_outer_port_synchronizes_region_component_event`, `console/tests/port_service_delete_test.py::PortServiceDeleteTests::test_inner_port_toggle_keeps_region_component_event_path`

### 查看组件探针概览

- Capability ID: `console.component.probe-summary`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_manage_component_probe]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/app_config/probe_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_manage_component_probe_summary_returns_probe_snapshot`

### Safely widen legacy recycle string columns

- Capability ID: `console.component.recycle-schema-upgrade`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.management.commands.migrate_service_recycle_fields.migrate_service_recycle_fields`
- 代码路径: `console/management/commands/migrate_service_recycle_fields.py`, `console/models/main.py`, `entrypoint.sh`
- 测试路径: `console/tests/recycle_schema_upgrade_test.py::RecycleSchemaUpgradeTests`, `console/tests/recycle_schema_upgrade_test.py::RecycleMySQLUpgradePlanTests`

### 保持共享配置文件挂载状态一致

- Capability ID: `console.component.shared-config-mount-consistency`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.views.app_config.app_mnt.AppMntView`
- 代码路径: `console/views/app_config/app_mnt.py`, `console/services/app_config/mnt_service.py`
- 测试路径: `console/tests/app_mnt_consistency_test.py::AppMntViewConsistencyTests::test_get_passes_mounted_pagination_to_service`, `console/tests/app_mnt_consistency_test.py::AppMntServiceConsistencyTests::test_batch_mount_stops_and_propagates_first_failure`, `console/tests/app_mnt_consistency_test.py::AppMntServiceConsistencyTests::test_batch_mount_rejects_missing_source_before_creating_any_relation`, `console/tests/app_mnt_consistency_test.py::AppMntServiceConsistencyTests::test_batch_mount_rolls_back_first_relation_when_second_mount_fails`, `console/tests/app_mnt_consistency_test.py::AppMntServiceConsistencyTests::test_batch_mount_logs_rollback_failure_and_preserves_original_error`, `console/tests/app_mnt_consistency_test.py::AppMntServiceConsistencyTests::test_batch_mount_logs_region_rollback_error_without_masking_mount_error`, `console/tests/app_mnt_consistency_test.py::AppMntServiceConsistencyTests::test_add_mount_compensates_region_when_console_persistence_fails`, `console/tests/app_mnt_consistency_test.py::AppMntServiceConsistencyTests::test_existing_config_mount_relation_remains_visible`, `console/tests/app_mnt_consistency_test.py::AppMntServiceConsistencyTests::test_existing_config_mount_relation_can_be_cancelled`, `console/tests/app_mnt_consistency_test.py::AppMntServiceConsistencyTests::test_cancel_mount_propagates_non_404_region_error`, `console/tests/app_mnt_consistency_test.py::AppMntServiceConsistencyTests::test_cancel_mount_cleans_console_relation_when_region_returns_404`

### 创建组件共享存储挂载

- Capability ID: `console.component.storage-create-mount`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_manage_component_storage#create_mnt]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/app_config/mnt_service.py`
- 测试路径: `console/tests/mcp_query_storage_ops_test.py::ManageComponentStorageTests.test_create_mnt_batches_mounts`

### 创建组件存储卷

- Capability ID: `console.component.storage-create-volume`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_manage_component_storage#create_volume]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/app_config/volume_service.py`
- 测试路径: `console/tests/mcp_query_storage_ops_test.py::ManageComponentStorageTests.test_create_volume_returns_created_and_volume`, `console/tests/mcp_query_storage_ops_test.py::ManageComponentStorageTests.test_create_volume_rejects_collision_with_existing_config_file_path`

### 过滤组件自定义卷列表中的内置卷类型

- Capability ID: `console.component.storage-custom-volume-filter`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.repositories.app_config.TenantServiceVolumnRepository.list_custom_volumes`
- 代码路径: `console/repositories/app_config.py`
- 测试路径: `console/tests/app_config_test.py::TenantServiceVolumnRepositoryTests.test_list_custom_volumes_treats_local_path_as_builtin_volume_type`

### Return not found when deleting a stale component volume

- Capability ID: `console.component.storage-delete-missing-volume`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `DELETE /console/teams/{tenantName}/apps/{serviceAlias}/volumes/{volume_id}`
- 代码路径: `console/views/app_config/app_volume.py`
- 测试路径: `console/tests/app_volume_view_test.py::AppVolumeManageViewTestCase::test_delete_returns_not_found_for_stale_volume`

### 删除组件共享存储挂载

- Capability ID: `console.component.storage-delete-mount`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_manage_component_storage#delete_mnt]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/app_config/mnt_service.py`
- 测试路径: `console/tests/mcp_query_storage_ops_test.py::ManageComponentStorageTests.test_delete_mnt_removes_relation`

### 删除组件存储卷

- Capability ID: `console.component.storage-delete-volume`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_manage_component_storage#delete_volume]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/app_config/volume_service.py`
- 测试路径: `console/tests/mcp_query_storage_ops_test.py::ManageComponentStorageTests.test_delete_volume_requires_force_branch`, `console/tests/mcp_query_storage_ops_test.py::ManageComponentStorageTests.test_delete_volume_success_branch`

### 查看组件存储概览

- Capability ID: `console.component.storage-summary`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_manage_component_storage]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/app_config/volume_service.py`, `console/services/app_config/mnt_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_manage_component_storage_summary_returns_storage_snapshot`, `console/tests/mcp_query_storage_ops_test.py::ManageComponentStorageTests.test_summary_includes_config_file_volumes`

### 拒绝操作其他组件的存储卷

- Capability ID: `console.component.storage-target-scope`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_manage_component_storage#update_volume]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/app_config/volume_service.py`
- 测试路径: `console/tests/mcp_query_storage_ops_test.py::ManageComponentStorageTests.test_update_volume_rejects_volume_id_from_another_component`

### Component Storage Update Capacity

- Capability ID: `console.component.storage-update-capacity`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.app_config.app_volume.AppVolumeManageView.put`
- 代码路径: `console/views/app_config/app_volume.py`
- 测试路径: `console/tests/app_volume_view_test.py::AppVolumeManageViewTestCase.test_put_allows_updating_volume_capacity_without_path_change`

### 按当前路径更新组件存储卷

- Capability ID: `console.component.storage-update-volume`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_manage_component_storage#update_volume]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/app_config/volume_service.py`
- 测试路径: `console/tests/mcp_query_storage_ops_test.py::ManageComponentStorageTests.test_update_volume_can_resolve_target_by_current_volume_path`

### Component Storage Update Volume Capacity

- Capability ID: `console.component.storage-update-volume-capacity`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_manage_component_storage]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/app_config/volume_service.py`
- 测试路径: `console/tests/mcp_query_storage_ops_test.py::ManageComponentStorageTests.test_update_volume_allows_capacity_change_without_path_change`

### 查看组件概览

- Capability ID: `console.component.summary`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_get_component_summary]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_component_summary_returns_aggregated_info`

### 数据中心路由释放后清理 TCP 端口映射

- Capability ID: `console.component.tcp-port-close-release`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app_config.port_service.AppPortService.manage_port`
- 代码路径: `console/services/app_config/port_service.py`
- 测试路径: `console/tests/port_service_delete_test.py::PortServiceDeleteTests::test_close_tcp_port_releases_all_region_routes_before_local_mapping`, `console/tests/port_service_delete_test.py::PortServiceDeleteTests::test_close_tcp_port_with_no_region_routes_deletes_stale_local_mapping`, `console/tests/port_service_delete_test.py::PortServiceDeleteTests::test_close_tcp_port_preserves_local_mapping_when_region_query_fails`, `console/tests/port_service_delete_test.py::PortServiceDeleteTests::test_close_tcp_port_preserves_local_mapping_when_region_delete_fails`

### 返回已受理的组件更新任务标识

- Capability ID: `console.component.upgrade-returns-task-id`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.app_manage.UpgradeAppView.post`
- 代码路径: `console/views/app_manage.py`
- 测试路径: `console/tests/component_upgrade_event_view_test.py::ComponentUpgradeEventViewTests`

### 被共享挂载时阻止删除组件存储卷

- Capability ID: `console.component.volume-delete-blocks-shared-mount`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app_config.volume_service.AppVolumeService.delete_service_volume_by_id`
- 代码路径: `console/services/app_config/volume_service.py`
- 测试路径: `console/tests/app_config_volume_delete_test.py::AppVolumeDeleteTests.test_delete_service_volume_rejects_shared_mount_even_when_forced`

### 清理确认前保留卷重试记录

- Capability ID: `console.component.volume-delete-safe-retry`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app_config.volume_service.AppVolumeService.delete_service_volume_by_id`
- 代码路径: `console/services/app_config/volume_service.py`
- 测试路径: `console/tests/app_config_volume_delete_test.py::AppVolumeDeleteSafetyTests`

### Forward stored capacity to reconcile PVC drift

- Capability ID: `console.component.volume-expansion-reconciles-drift`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.app_config.app_volume.AppVolumeManageView.put`
- 代码路径: `console/views/app_config/app_volume.py`
- 测试路径: `console/tests/app_volume_view_test.py::AppVolumeManageViewTestCase::test_put_forwards_same_capacity_for_pvc_reconciliation`

### Propagate PVC volume expansion runtime fields

- Capability ID: `console.component.volume-expansion-runtime`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `service_method`
- 业务入口: `console.services.app_config.volume_service.AppVolumeService.get_service_volumes`
- 代码路径: `console/services/app_config/volume_service.py`
- 测试路径: `console/tests/app_volume_service_expansion_test.py::AppVolumeServiceExpansionTestCase::test_attach_volume_runtime_status_merges_expansion_fields`

### Validate and forward component volume expansion

- Capability ID: `console.component.volume-expansion-update`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.app_config.app_volume.AppVolumeManageView.put`
- 代码路径: `console/views/app_config/app_volume.py`
- 测试路径: `console/tests/app_volume_view_test.py::AppVolumeManageViewTestCase::test_put_rejects_volume_capacity_shrink`

### 组件存储名称类型校验

- Capability ID: `console.component.volume-name-input-validation`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.views.app_config.app_volume.AppVolumeView.post`
- 代码路径: `console/views/app_config/app_volume.py`
- 测试路径: `console/tests/app_volume_name_validation_test.py::AppVolumeNameValidationTests`

### 副作用前拒绝外部组件卷更新

- Capability ID: `console.component.volume-update-rejects-foreign-owner`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.app_config.app_volume.AppVolumeManageView.put`
- 代码路径: `console/views/app_config/app_volume.py`
- 测试路径: `console/tests/app_volume_view_test.py::AppVolumeManageViewTestCase.test_put_rejects_volume_owned_by_another_component_before_side_effects`

### 配置已存在时返回预期冲突并停止上报

- Capability ID: `console.config.expected-conflict`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `package_function`
- 业务入口: `console.views.base.custom_exception_handler`
- 代码路径: `console/views/base.py`, `goodrain_web/sentry_config.py`
- 测试路径: `console/tests/regionapibaseclient_test.py::RegionApiBaseHttpClientTestCase.test_config_exist_error_returns_conflict_response`, `console/tests/sentry_config_test.py::test_before_send_drops_expected_config_conflict`

### 按已应用迁移状态补齐缺失的关键业务表

- Capability ID: `console.database.repair-missing-applied-required-tables`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `repair_legacy_schema.repair_missing_required_tables`
- 代码路径: `console/management/commands/repair_legacy_schema.py`, `entrypoint.sh`
- 测试路径: `console/tests/applied_schema_repair_test.py::AppliedSchemaRepairTests`

### 启动前核验关键模型注册与表列完整性

- Capability ID: `console.database.required-schema-startup-gate`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `entrypoint migrate then verify_required_schema`
- 代码路径: `entrypoint.sh`, `console/management/commands/verify_required_schema.py`
- 测试路径: `console/tests/entrypoint_test.py::EntrypointGunicornTest.test_database_startup_plans_repairs_before_applying_and_migrating`, `console/tests/schema_verification_test.py::RequiredSchemaVerificationTestCase`

### 统一瞬时数据库不可用响应

- Capability ID: `console.database.transient-unavailable`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `package_function`
- 业务入口: `console.utils.database_errors.is_transient_database_error`
- 代码路径: `console/utils/database_errors.py`, `console/views/base.py`, `goodrain_web/sentry_config.py`
- 测试路径: `console/tests/regionapibaseclient_test.py::RegionApiBaseHttpClientTestCase.test_transient_database_error_returns_retryable_503`, `console/tests/sentry_config_test.py::test_before_send_groups_transient_database_outages_with_stable_fingerprint`

### 旧市场安装兼容新交付版本升级

- Capability ID: `console.delivery.legacy-market-upgrade`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.delivery_upgrade_source.DeliveryUpgradeSource`
- 代码路径: `console/services/delivery_upgrade_source.py`, `console/services/market_app_service.py`, `console/services/upgrade_services.py`, `console/services/app_actions/properties_changes.py`
- 测试路径: `console/tests/delivery_legacy_upgrade_test.py::DeliveryLegacyUpgradeTest`

### 处理并发重复组件依赖

- Capability ID: `console.dependency.concurrent-duplicate`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app_config.app_relation_service.AppServiceRelationService.add_service_dependency`
- 代码路径: `console/services/app_config/app_relation_service.py`
- 测试路径: `console/tests/app_relation_service_test.py::AppRelationServiceTests.test_add_service_dependency_converts_insert_race_to_existing_relation`

### Dependency Invalid Container Port

- Capability ID: `console.dependency.invalid-container-port`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app_config.app_relation_service.AppServiceRelationService`
- 代码路径: `console/services/app_config/app_relation_service.py`
- 测试路径: `console/tests/app_relation_service_test.py::AppRelationServiceTests.test_add_service_dependency_rejects_unknown_dep_service_port`

### 离线模式禁用部署诊断上报

- Capability ID: `console.deploy-diagnostics.offline-mode`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.enterprise_first_deploy_service.EnterpriseFirstDeployService`
- 代码路径: `console/services/enterprise_first_deploy_service.py`, `console/utils/offline.py`
- 测试路径: `console/tests/enterprise_first_deploy_service_test.py::EnterpriseFirstDeployServiceTests.test_offline_mode_does_not_start_report_sweeper`, `console/tests/enterprise_first_deploy_service_test.py::EnterpriseFirstDeployServiceTests.test_online_mode_starts_report_sweeper`, `console/tests/enterprise_first_deploy_service_test.py::EnterpriseFirstDeployServiceTests.test_offline_mode_skips_report_request`, `console/tests/enterprise_first_deploy_service_test.py::EnterpriseFirstDeployServiceTests.test_offline_mode_does_not_create_deploy_tracking`, `console/tests/enterprise_first_deploy_service_test.py::EnterpriseFirstDeployServiceTests.test_offline_mode_does_not_persist_source_check_failure`, `console/tests/enterprise_first_deploy_service_test.py::EnterpriseFirstDeployServiceTests.test_offline_mode_marks_first_deploy_report_handled_without_thread`, `console/tests/enterprise_first_deploy_service_test.py::EnterpriseFirstDeployServiceTests.test_offline_mode_removes_unreported_deploy_attempt`, `console/tests/enterprise_first_deploy_service_test.py::EnterpriseFirstDeployServiceTests.test_offline_mode_forgets_unpersisted_report`

### 源码构建源检测失败诊断埋点

- Capability ID: `console.deploy-diagnostics.source-check`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.views.app_create.app_check.AppCheck.get`
- 代码路径: `console/views/app_create/app_check.py`, `console/services/source_component_service.py`, `console/services/enterprise_first_deploy_service.py`
- 测试路径: `console/tests/app_check_view_test.py::AppCheckSourceDiagnosticTests.test_get_reports_source_check_failure_without_changing_response`, `console/tests/source_component_service_test.py::SourceComponentServiceTests.test_auto_create_component_raises_on_check_failure`, `console/tests/enterprise_first_deploy_service_test.py::EnterpriseFirstDeployServiceTests.test_report_source_check_failure_sends_pre_deploy_diagnostic`

### 部署失败 v3 诊断埋点

- Capability ID: `console.deploy-diagnostics.v3`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.enterprise_first_deploy_service.EnterpriseFirstDeployService`
- 代码路径: `console/services/enterprise_first_deploy_service.py`, `console/repositories/first_deploy_repo.py`, `console/views/app_create/app_build.py`, `console/views/app_manage.py`, `console/services/market_app_service.py`, `console/services/platform_plugin_service.py`, `console/services/source_component_service.py`, `console/services/package_component_service.py`
- 测试路径: `console/tests/enterprise_first_deploy_service_test.py`, `console/tests/app_build_first_deploy_test.py::AppBuildFirstDeployTrackingTests.test_app_build_tracks_source_image_and_package_deploy_types`, `console/tests/market_app_first_deploy_test.py::MarketAppFirstDeployTrackingTests.test_install_app_reports_first_deploy_tracking_for_market_install`, `console/tests/compose_check_first_deploy_test.py`, `console/tests/compose_build_first_deploy_test.py::ComposeBuildFirstDeployTrackingTests.test_compose_build_tracks_first_deploy_and_binds_all_component_events`, `console/tests/auto_create_first_deploy_tracking_test.py`, `console/tests/platform_plugin_first_deploy_test.py::PlatformPluginFirstDeployTrackingTests.test_install_platform_plugin_reports_first_deploy_tracking`

### 拒绝既不是 IP 也不是域名的非法端点地址

- Capability ID: `console.endpoint-address.reject-invalid-format`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.validation.validate_endpoint_address`
- 代码路径: `console/utils/validation.py`
- 测试路径: `console/tests/utils/validation_test.py::EndpointValidationTests.test_validate_endpoint_address_rejects_invalid_format`

### 拒绝 unspecified 和 loopback 的端点地址

- Capability ID: `console.endpoint-address.reject-special-ranges`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.validation.validate_endpoint_address`
- 代码路径: `console/utils/validation.py`
- 测试路径: `console/tests/utils/validation_test.py::EndpointValidationTests.test_validate_endpoint_address_rejects_special_ranges`

### 在多端点校验前规范化协议和端口

- Capability ID: `console.endpoint-list.normalize-scheme-port`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.validation.validate_endpoints_info`
- 代码路径: `console/utils/validation.py`
- 测试路径: `console/tests/utils/validation_test.py::EndpointValidationTests.test_validate_endpoints_info_normalizes_scheme_and_port`

### 在多实例端点列表中拒绝重复地址

- Capability ID: `console.endpoint-list.reject-duplicate`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.validation.validate_endpoints_info`
- 代码路径: `console/utils/validation.py`
- 测试路径: `console/tests/utils/validation_test.py::EndpointValidationTests.test_validate_endpoints_info_rejects_duplicate_addresses`

### 处理企业配置并发初始化

- Capability ID: `console.enterprise-config.concurrent-initialization`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.config_service.ConfigService.add_config`
- 代码路径: `console/services/config_service.py`
- 测试路径: `console/tests/config_service_test.py::EnterpriseConfigServiceTests.test_add_config_returns_existing_record_when_concurrent_create_wins`, `console/tests/config_service_test.py::EnterpriseConfigServiceTests.test_initialization_uses_config_created_after_bulk_lookup`

### get_custom_fields 包含被禁用的布尔字段

- Capability ID: `console.enterprise-config.custom-fields-disabled-bool`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.config_service.EnterpriseConfigService.get_custom_fields`
- 代码路径: `console/services/config_service.py`
- 测试路径: `console/tests/config_service_test.py::EnterpriseConfigServiceTests.test_get_custom_fields_includes_disabled_bool_fields`

### 解析企业配置服务用户上下文

- Capability ID: `console.enterprise-config.user-context`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.config_service.EnterpriseConfigService.__init__`
- 代码路径: `console/services/config_service.py`
- 测试路径: `console/tests/config_service_test.py::EnterpriseConfigServiceTests.test_enterprise_config_service_defaults_user_id_to_none`, `console/tests/config_service_test.py::EnterpriseConfigServiceTests.test_enterprise_config_service_keeps_explicit_user_id`

### 集群初始化前返回空默认区域

- Capability ID: `console.enterprise-init.empty-region`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.team.InitDefaultInfoView.post`
- 代码路径: `console/views/team.py`
- 测试路径: `console/tests/team_init_default_view_test.py::InitDefaultInfoViewTestCase.test_post_returns_null_default_region_when_enterprise_has_no_regions`

### Isolate team quotas and usage by cluster

- Capability ID: `console.enterprise-teams.region-resource-quotas`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.team_services.TeamService.jg_teams`
- 代码路径: `console/services/team_services.py`
- 测试路径: `console/tests/enterprise_teams_query_scope_test.py::EnterpriseTeamsQueryScopeTest.test_jg_teams_uses_region_config_order_and_skips_orphan_relations`

### 集群资源无响应时保留团队列表

- Capability ID: `console.enterprise-teams.unavailable-region-response`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.team_services.TeamService.get_region_tenant`
- 代码路径: `console/services/team_services.py`
- 测试路径: `console/tests/enterprise_teams_query_scope_test.py::EnterpriseTeamsQueryScopeTest.test_missing_region_response_does_not_break_the_team_list`

### 解码云市绑定企业的认证信息

- Capability ID: `console.enterprise.bind-market-token-decode`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.enterprise_active.BindMarketEnterpriseOptimizAccessTokenView.post`
- 代码路径: `console/views/enterprise_active.py`
- 测试路径: `console/tests/bind_market_token_decode_test.py::BindMarketTokenDecodeTest.test_market_info_is_base64_decoded`

### Platform component replica health and completion across region upgrades

- Capability ID: `console.enterprise.component-health-upgrade-compatibility`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.enterprise_services.EnterpriseServices.get_rbdcomponents`
- 代码路径: `console/services/enterprise_services.py`
- 测试路径: `console/tests/enterprise_component_health_test.py::EnterpriseComponentHealthTest`

### 查看集群控制面组件列表

- Capability ID: `console.enterprise.region-component-list`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_query_region_rbd_components]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_query_region_rbd_components_returns_components_for_enterprise_admin`

### 创建企业集群

- Capability ID: `console.enterprise.region-create`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_create_region]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceRegionMutationTests.test_create_region_executes_directly`

### 集群仪表盘目标缺失时返回 404

- Capability ID: `console.enterprise.region-dashboard-not-found`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.enterprise.EnterpriseRegionDashboard.dispatch`
- 代码路径: `console/views/enterprise.py`
- 测试路径: `console/tests/enterprise_region_dashboard_notfound_test.py::EnterpriseRegionDashboardNotFoundTest.test_missing_region_returns_clean_404`

### 删除企业集群

- Capability ID: `console.enterprise.region-delete`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_delete_region]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceRegionMutationTests.test_delete_region_executes_directly`

### 查看企业集群详情

- Capability ID: `console.enterprise.region-detail`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_get_region_detail]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_get_region_detail_returns_region_data`

### 按集群名称查看企业集群详情

- Capability ID: `console.enterprise.region-detail-by-name`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_get_region_detail]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_get_region_detail_accepts_region_name`

### 不同集群 ID 无效时不跨字段回退

- Capability ID: `console.enterprise.region-detail-no-cross-fallback`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_get_region_detail]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_get_region_detail_does_not_override_distinct_bad_region_id`

### 集群详情支持从集群 ID 回退到名称查询

- Capability ID: `console.enterprise.region-detail-region-name-fallback`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_get_region_detail]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_get_region_detail_treats_missing_region_id_as_region_name`

### 集群详情工具 schema 暴露集群名称参数

- Capability ID: `console.enterprise.region-detail-schema`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service._tool_get_region_detail`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_get_region_detail_schema_accepts_region_name`

### 查看企业集群列表

- Capability ID: `console.enterprise.region-list`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_query_regions]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_query_regions_requires_enterprise_admin`, `console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_query_regions_returns_paginated_regions_for_enterprise_admin`, `console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_query_regions_rejects_cross_enterprise_access_for_enterprise_admin`

### 校验企业集群列表访问权限

- Capability ID: `console.enterprise.region-list-authz`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.query_regions`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_query_regions_requires_enterprise_admin`, `console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_query_regions_rejects_cross_enterprise_access_for_enterprise_admin`

### 查看集群节点详情

- Capability ID: `console.enterprise.region-node-detail`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_get_region_node_detail]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_get_region_node_detail_returns_node_detail_for_enterprise_admin`

### 查看集群节点列表

- Capability ID: `console.enterprise.region-node-list`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_query_region_nodes]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_query_region_nodes_returns_nodes_for_enterprise_admin`

### 更新企业集群

- Capability ID: `console.enterprise.region-update`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_update_region]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceRegionMutationTests.test_update_region_executes_directly_with_merged_full_payload`

### 企业资源分类缺失时保留正常响应

- Capability ID: `console.enterprise.resource-category-ordering`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.enterprise.EnterpriseNamespaceResource.get / EnterpriseConvertResource.get`
- 代码路径: `console/views/enterprise.py`
- 测试路径: `console/tests/enterprise_resource_categories_test.py::EnterpriseNamespaceResourceCategoriesTests`, `console/tests/enterprise_resource_categories_test.py::EnterpriseConvertResourceCategoriesTests`

### 批量解析组件事件依赖名称

- Capability ID: `console.events.batch-dependencies`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.event_dependencies.populate_event_dependencies`
- 代码路径: `console/services/event_dependencies.py`, `console/views/app_event.py`, `console/services/kubeblocks_service.py`
- 测试路径: `console/tests/event_dependencies_test.py::EventDependenciesTests`

### 统一外部 HTTP 连接故障响应

- Capability ID: `console.external-http.unavailable-response`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `package_function`
- 业务入口: `console.utils.external_http_errors.is_retryable_external_http_error`
- 代码路径: `console/utils/external_http_errors.py`, `console/views/base.py`, `goodrain_web/sentry_config.py`
- 测试路径: `console/tests/regionapibaseclient_test.py::RegionApiBaseHttpClientTestCase.test_external_http_failure_returns_retryable_502`, `console/tests/sentry_config_test.py::test_before_send_groups_external_http_failures_by_host_and_path`

### 文件管理区域请求使用选定容器与更长超时

- Capability ID: `console.file-manage.region-request-timeout`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `www.apiclient.regionapi.RegionInvokeApi.get_files`
- 代码路径: `www/apiclient/regionapi.py`
- 测试路径: `console/tests/file_manage_service_test.py::test_region_api_get_files_uses_container_name_and_longer_timeout`

### 列出文件管理内容时透传用户选择的容器名

- Capability ID: `console.file-manage.selected-container-forwarding`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.group_service.GroupService.get_file_and_dir`
- 代码路径: `console/services/group_service.py`, `console/views/app_overview.py`
- 测试路径: `console/tests/file_manage_service_test.py::test_get_file_and_dir_forwards_selected_container_name`

### Proxy batch file operations within authenticated component scope

- Capability ID: `console.file-manager.scoped-batch-operations`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.views.file_operate.FileOperateProxyView`
- 代码路径: `console/views/file_operate.py`, `console/urls/__init__.py`, `console/views/app_overview.py`, `console/utils/realtime_proxy.py`
- 测试路径: `console/tests/file_operate_access_test.py::FileOperateAccessTests.test_batch_operations_use_authenticated_component_proxy_and_routes`, `console/tests/file_operate_access_test.py::FileOperateAccessTests.test_metadata_only_file_context_does_not_list_the_container`, `console/tests/file_operate_access_test.py::FileOperateAccessTests.test_automatic_file_upstream_uses_configured_region_host`

### Authenticate and authorize component file management

- Capability ID: `console.file-operate.authenticated-component-proxy`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `FileOperateProxyView`
- 代码路径: `console/views/file_operate.py`
- 测试路径: `console/tests/file_operate_access_test.py::FileOperateAccessTests`

### Prevent anonymous generic proxy access to container files

- Capability ID: `console.file-operate.generic-proxy-denial`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `RegionRealtimeProxyView.dispatch`
- 代码路径: `console/views/realtime_proxy.py`, `console/utils/realtime_proxy.py`
- 测试路径: `console/tests/file_operate_access_test.py::FileOperateAccessTests`

### 文件操作支持已配置 HTTPS Region API 的双向证书认证

- Capability ID: `console.file-operate.mutual-tls-upstream`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.realtime_proxy.proxy_http_request`
- 代码路径: `console/utils/realtime_proxy.py`
- 测试路径: `console/tests/file_operate_mtls_test.py::FileOperateMTLSTests`

### Preserve raw multipart and streaming transfers with trusted component credentials

- Capability ID: `console.file-operate.raw-authorized-transfer`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `proxy_http_request(file_scope)`
- 代码路径: `console/utils/realtime_proxy.py`, `console/views/file_operate.py`
- 测试路径: `console/tests/file_operate_access_test.py::FileOperateAccessTests`

### Return a component file proxy address compatible with the existing UI

- Capability ID: `console.file-operate.scoped-file-url`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `ManageFile.get`
- 代码路径: `console/views/app_overview.py`, `console/urls/__init__.py`, `console/utils/realtime_proxy.py`
- 测试路径: `console/tests/file_operate_access_test.py::FileOperateAccessTests`

### Authenticated native download preserves range responses

- Capability ID: `console.file-transfer.native-download`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.file_operate.FileOperateProxyView`
- 代码路径: `console/views/file_operate.py`, `console/utils/realtime_proxy.py`
- 测试路径: `console/tests/file_operate_access_test.py::FileOperateAccessTests.test_native_download_uses_login_cookie_and_preserves_range_headers`

### Transfer operations retain component scope and permissions

- Capability ID: `console.file-transfer.scoped-proxy`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.file_operate.FileOperateProxyView`
- 代码路径: `console/views/file_operate.py`
- 测试路径: `console/tests/file_operate_access_test.py::FileOperateAccessTests.test_transfer_operations_are_allowlisted_and_component_scoped`

### 兼容首次部署追踪记录并发清理

- Capability ID: `console.first-deploy.concurrent-record-cleanup`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `dao_method`
- 业务入口: `console.repositories.first_deploy_repo.EnterpriseFirstDeployRepository.update_payload`
- 代码路径: `console/repositories/first_deploy_repo.py`
- 测试路径: `console/tests/first_deploy_repo_test.py::EnterpriseFirstDeployRepositoryConcurrencyTests`

### VM create tracking preserves the real database transaction

- Capability ID: `console.first-deploy.vm-create-tracking`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.app_create.vm_run.VMRunCreateView.post`
- 代码路径: `console/views/app_create/vm_run.py`
- 测试路径: `console/tests/deploy_diagnostics_extended_entrypoints_test.py::ExtendedDeployDiagnosticsEntrypointTests.test_vm_create_tracks_and_marks_success_without_deploy_event`

### Delete missing gateway certificate idempotently

- Capability ID: `console.gateway.certificate-delete-idempotent`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `DELETE /console/teams/{tenant}/certificates/{certificate_id}`
- 代码路径: `console/views/app_config/app_domain.py`
- 测试路径: `console/tests/app_domain_certificate_test.py::TenantCertificateDeleteTests::test_delete_missing_certificate_is_idempotent`

### Manage gateway client CA certificates

- Capability ID: `console.gateway.client-ca-management`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app_config.domain_service.DomainService.add_certificate`
- 代码路径: `console/services/app_config/domain_service.py`, `console/utils/certutil.py`
- 测试路径: `console/tests/app_domain_certificate_test.py::GatewayClientCAManagementTests`, `console/tests/utils/certutil_test.py::CertUtilTests.test_validate_ca_certificate`

### Gateway Component Env Upsert Schema

- Capability ID: `console.gateway.component-env-upsert-schema`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.gateway.component-env-upsert-schema]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_manage_component_envs_schema_exposes_single_item_upsert_guidance`

### create_app 对非法应用名返回结构化错误详情

- Capability ID: `console.gateway.create-app-invalid-display-name`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.gateway.create-app-invalid-display-name]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_app_returns_structured_details_for_illegal_app_name`

### Gateway Create App K8s Name Schema

- Capability ID: `console.gateway.create-app-k8s-name-schema`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.gateway.create-app-k8s-name-schema]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_create_app_tool_schema_exposes_k8s_app_constraints`

### 创建 HTTP 网关规则

- Capability ID: `console.gateway.create-http-rule`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_create_gateway_rules]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/app_config/domain_service.py`, `console/services/app_config/port_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_gateway_rules_http_returns_bound_rule`

### 创建 TCP 网关规则

- Capability ID: `console.gateway.create-tcp-rule`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_create_gateway_rules]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/app_config/domain_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_gateway_rules_tcp_returns_bound_rule`

### Gateway Dependency Container Port Schema

- Capability ID: `console.gateway.dependency-container-port-schema`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.gateway.dependency-container-port-schema]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_manage_component_dependency_schema_exposes_container_port_guidance`

### Proxy gateway domain mTLS updates

- Capability ID: `console.gateway.domain-mtls-proxy`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `www.apiclient.regionapi.RegionInvokeApi.api_gateway_delete_proxy`
- 代码路径: `www/apiclient/regionapi.py`
- 测试路径: `console/tests/app_domain_certificate_test.py::GatewayMTLSProxyTests`

### 组件端口不存在时拒绝绑定域名

- Capability ID: `console.gateway.domain-port-required`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.app_config.app_domain.ServiceDomainView.post`
- 代码路径: `console/views/app_config/app_domain.py`
- 测试路径: `console/tests/service_domain_view_test.py::ServiceDomainViewTests.test_post_rejects_missing_component_port_before_binding_domain`

### Validate domain query component ports

- Capability ID: `console.gateway.domain-query-port-validation`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.app_config.app_domain.ServiceDomainView.get`
- 代码路径: `console/views/app_config/app_domain.py`
- 测试路径: `console/tests/service_domain_port_validation_test.py::ServiceDomainPortValidationTests`

### 对外端口未开启时拦截 HTTP 网关创建

- Capability ID: `console.gateway.http-port-not-open`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.create_gateway_rules[http]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_gateway_rules_http_rejects_when_outer_port_is_unavailable`

### HTTP 网关开端口失败时拦截创建

- Capability ID: `console.gateway.http-port-open-failure`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.create_gateway_rules[http]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_gateway_rules_http_rejects_port_open_failure`

### 创建 HTTP 网关规则时必须提供 http 参数

- Capability ID: `console.gateway.http-required`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.create_gateway_rules[http]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_gateway_rules_requires_http_payload`

### 拦截重复的 HTTP 网关规则

- Capability ID: `console.gateway.http-rule-guard`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.create_gateway_rules[http]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_gateway_rules_http_rejects_duplicate_rule`

### 第三方组件不支持 HTTP 网关策略时拦截创建

- Capability ID: `console.gateway.http-third-party-guard`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.create_gateway_rules[http]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_gateway_rules_http_rejects_invalid_third_party_component`

### 暴露组件端口管理操作枚举

- Capability ID: `console.gateway.operation-schema`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service._tool_manage_component_ports`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_manage_component_ports_tool_schema_exposes_operation_enum`

### 暴露组件端口操作枚举

- Capability ID: `console.gateway.port-action-schema`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service._tool_handle_component_ports`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_handle_component_ports_tool_schema_exposes_action_enum`

### Gateway Port Constraints Schema

- Capability ID: `console.gateway.port-constraints-schema`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.gateway.port-constraints-schema]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_manage_component_ports_tool_schema_exposes_port_constraints`

### 暴露组件端口协议枚举

- Capability ID: `console.gateway.port-protocol-schema`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service._tool_manage_component_ports`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_manage_component_ports_tool_schema_exposes_protocol_enum`

### 拦截不支持的网关协议

- Capability ID: `console.gateway.protocol-guard`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.create_gateway_rules`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_gateway_rules_rejects_invalid_protocol`

### 校验网关规则输入

- Capability ID: `console.gateway.rule-input-validation`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_create_gateway_rules]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_gateway_rules_http_returns_bound_rule`, `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_gateway_rules_http_validates_nested_required_fields`, `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_gateway_rules_http_rejects_unknown_component_port`, `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_gateway_rules_tcp_validates_nested_required_fields`, `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_gateway_rules_tcp_rejects_invalid_endpoint`, `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_gateway_rules_tcp_rejects_unknown_component_port`, `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_gateway_rules_schema_describes_nested_requirements`

### Gateway Source Code From Schema

- Capability ID: `console.gateway.source-code-from-schema`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.gateway.source-code-from-schema]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_create_component_from_source_schema_exposes_code_from_guidance`

### TCP访问地址校验及规则归属保护

- Capability ID: `console.gateway.tcp-endpoint-validation`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.app_config.domain_service.DomainService.bind_tcpdomain / update_tcpdomain`
- 代码路径: `console/services/app_config/domain_service.py`, `console/views/app_config/app_domain.py`
- 测试路径: `console/tests/tcp_endpoint_validation_test.py::TCPEndpointValidationTests`

### TCP 网关开端口失败时拦截创建

- Capability ID: `console.gateway.tcp-port-open-failure`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.create_gateway_rules[tcp]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_gateway_rules_tcp_rejects_port_open_failure`

### 创建 TCP 网关规则时必须提供 tcp 参数

- Capability ID: `console.gateway.tcp-required`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.create_gateway_rules[tcp]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_gateway_rules_requires_tcp_payload`

### 第三方组件不支持 TCP 网关策略时拦截创建

- Capability ID: `console.gateway.tcp-third-party-guard`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.create_gateway_rules[tcp]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_gateway_rules_tcp_rejects_invalid_third_party_component`

### Authorize TCP traffic policy changes and preserve component detail fields

- Capability ID: `console.gateway.tcp-traffic-policy`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `POST /console/v2/proxy-pass/gateway/{tenant}/routes/tcp/{name}/traffic-policy`
- 代码路径: `console/views/tcp_traffic_policy.py`, `console/views/app_config/app_port.py`
- 测试路径: `console/tests/tcp_traffic_policy_test.py::TCPTrafficPolicyTests`, `console/tests/http_port_tcp_exposure_test.py::HTTPPortTCPExposureTests.test_port_details_preserve_traffic_policy_and_ready_nodes`

### Gray release propagates route update errors

- Capability ID: `console.gray-release.route-update-errors-propagate`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.gray_release_service.GrayReleaseService._update_apisix_route_weights`
- 代码路径: `console/services/gray_release_service.py`
- 测试路径: `console/tests/gray_release_service_test.py::GrayReleaseRouteUpdateTests.test_update_apisix_route_weights_propagates_region_errors`

### Gray Release Update Route Query Params

- Capability ID: `console.gray-release.update-route-query-params`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.gray_release_service.GrayReleaseService.update_route`
- 代码路径: `console/services/gray_release_service.py`
- 测试路径: `console/tests/gray_release_service_test.py::GrayReleaseRouteUpdateTests.test_update_apisix_route_weights_keeps_service_alias_and_port_in_query`

### Gray Release Update Route Query Uses Original Port

- Capability ID: `console.gray-release.update-route-query-uses-original-port`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.gray_release_service.GrayReleaseService.update_route`
- 代码路径: `console/services/gray_release_service.py`
- 测试路径: `console/tests/gray_release_service_light_test.py::GrayReleaseRouteUpdateLightTests.test_update_route_query_uses_original_service_port_when_ports_differ`

### 上传软件包组件禁止快速复制

- Capability ID: `console.groupcopy.package-build-guard`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.groupcopy_service.GroupAppCopyService.get_modify_group_metadata`
- 代码路径: `console/services/groupcopy_service.py`
- 测试路径: `console/tests/groupcopy_service_test.py::GroupAppCopyServiceTests.test_get_modify_group_metadata_rejects_package_build`

### 删除 Helm 发布并清理来源记录

- Capability ID: `console.helm-release.delete`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.team_resources.HelmReleaseDetailView.delete`
- 代码路径: `console/views/team_resources.py`
- 测试路径: `console/tests/team_resources_test.py::HelmReleasesViewTestCase`

### 查看 Helm 发布详情

- Capability ID: `console.helm-release.detail`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.team_resources.HelmReleaseDetailView.get`
- 代码路径: `console/views/team_resources.py`
- 测试路径: `console/tests/team_resources_test.py::HelmReleasesViewTestCase.test_get_enriches_helm_release_detail_with_source_info`

### 查看 Helm 发布历史

- Capability ID: `console.helm-release.history`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.team_resources.HelmReleaseHistoryView.get`
- 代码路径: `console/views/team_resources.py`
- 测试路径: `console/tests/team_resources_test.py::HelmReleasesViewTestCase.test_get_uses_team_namespace_for_helm_release_history`

### 安装 Helm 发布并保存来源记录

- Capability ID: `console.helm-release.install`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.team_resources.HelmReleasesView.post`
- 代码路径: `console/views/team_resources.py`
- 测试路径: `console/tests/team_resources_test.py::HelmReleasesViewTestCase.test_post_persists_install_source_after_success`

### 查看 Helm 发布列表

- Capability ID: `console.helm-release.list`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.team_resources.HelmReleasesView.get`
- 代码路径: `console/views/team_resources.py`
- 测试路径: `console/tests/team_resources_test.py::HelmReleasesViewTestCase.test_get_enriches_helm_release_list_with_source_info`

### 操作前解析 Helm 商店来源信息

- Capability ID: `console.helm-release.resolve-store-source`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.views.team_resources.Resolve store-backed helm source metadata`
- 代码路径: `console/views/team_resources.py`
- 测试路径: `console/tests/team_resources_test.py::HelmReleasesViewTestCase.test_post_enriches_store_install_with_saved_repo_metadata`

### 回滚 Helm 发布

- Capability ID: `console.helm-release.rollback`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.team_resources.HelmReleaseRollbackView.post`
- 代码路径: `console/views/team_resources.py`
- 测试路径: `console/tests/team_resources_test.py::HelmReleasesViewTestCase.test_post_uses_team_namespace_for_helm_release_rollback`

### 追踪 Helm 发布来源信息

- Capability ID: `console.helm-release.source-tracking`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.views.team_resources.Helm release source persistence lifecycle`
- 代码路径: `console/views/team_resources.py`
- 测试路径: `console/tests/team_resources_test.py::HelmReleasesViewTestCase.test_post_persists_install_source_after_success`, `console/tests/team_resources_test.py::HelmReleasesViewTestCase.test_put_persists_upgrade_source_after_success`, `console/tests/team_resources_test.py::HelmReleasesViewTestCase.test_delete_cleans_up_saved_install_source_after_success`

### 在团队命名空间内执行 Helm 操作

- Capability ID: `console.helm-release.team-namespace-ops`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.views.team_resources.Helm release lifecycle uses tenant namespace`
- 代码路径: `console/views/team_resources.py`
- 测试路径: `console/tests/team_resources_test.py::HelmReleasesViewTestCase.test_post_uses_team_namespace_for_helm_install`, `console/tests/team_resources_test.py::HelmReleasesViewTestCase.test_delete_uses_team_namespace_for_helm_release_uninstall`, `console/tests/team_resources_test.py::HelmReleasesViewTestCase.test_put_uses_team_namespace_for_helm_release_upgrade`, `console/tests/team_resources_test.py::HelmReleasesViewTestCase.test_post_uses_team_namespace_for_helm_release_rollback`

### 升级 Helm 发布并保存来源记录

- Capability ID: `console.helm-release.upgrade`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.team_resources.HelmReleaseDetailView.put`
- 代码路径: `console/views/team_resources.py`
- 测试路径: `console/tests/team_resources_test.py::HelmReleasesViewTestCase.test_put_persists_upgrade_source_after_success`

### 持久化前校验 Helm 仓库字段

- Capability ID: `console.helm-repo.input-length`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.helm_app.HelmRepo`
- 代码路径: `console/views/helm_app.py`
- 测试路径: `console/tests/helm_repo_view_test.py::HelmRepoViewTests.test_post_rejects_repo_url_longer_than_model_limit`, `console/tests/helm_repo_view_test.py::HelmRepoViewTests.test_put_rejects_repo_url_longer_than_model_limit`, `console/tests/helm_repo_view_test.py::HelmRepoViewTests.test_post_accepts_repo_url_at_model_limit`, `console/tests/helm_repo_view_test.py::HelmRepoViewTests.test_post_rejects_missing_or_overlong_repo_identity`

### 构建 Helm 应用模板

- Capability ID: `console.helm.build`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_build_helm_app]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/helm_app.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_build_helm_app_generates_template`

### 检查 Helm 应用

- Capability ID: `console.helm.check`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_check_helm_app]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/helm_app.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_check_helm_app_returns_check_result`

### Helm DaemonSet 资源映射为组件模板

- Capability ID: `console.helm.daemonset-template`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.helm_app_yaml.HelmAppService.generate_template`
- 代码路径: `console/services/helm_app_yaml.py`
- 测试路径: `console/tests/app_manage_test.py::ComponentDaemonSetSupportTests.test_helm_template_maps_daemonset_resource_type`

### 解析 Harbor 镜像推送 Webhook

- Capability ID: `console.image-webhook.harbor-push-artifact`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.webhook.parse_image_webhook_payload`
- 代码路径: `console/views/webhook.py`
- 测试路径: `console/tests/webhook_test.py::ImageWebhookPayloadTestCase`

### Console 镜像 Python 3.6 websocket-client 兼容性

- Capability ID: `console.image.python36-websocket-client`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `other`
- 业务入口: `requirements.txt`
- 代码路径: `Dockerfile`, `requirements.txt`
- 测试路径: `console/tests/dependency_compat_test.py::ConsoleImageDependencyCompatibilityTests`

### 根据仓库前缀识别 runner 镜像

- Capability ID: `console.image.runner-detect`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.runner_util.is_runner`
- 代码路径: `console/utils/runner_util.py`
- 测试路径: `console/tests/utils/image_classify_test.py::ImageClassifyTests.test_is_runner`

### 为非 docker 类语言识别基于 runner 的 slug 镜像

- Capability ID: `console.image.slug-detect`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.slug_util.is_slug`
- 代码路径: `console/utils/slug_util.py`
- 测试路径: `console/tests/utils/image_classify_test.py::ImageClassifyTests.test_is_slug`

### 初始化时优先选择最新待处理集群

- Capability ID: `console.init-cluster.prefer-latest-pending`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.repositories.init_cluster.Cluster.get_rke_cluster_exclude_integrated`
- 代码路径: `console/repositories/init_cluster.py`
- 测试路径: `console/tests/init_cluster_test.py::ClusterRepositoryTests.test_get_rke_cluster_exclude_integrated_prefers_latest_pending_cluster`

### 回收空白联通集群用于重新初始化

- Capability ID: `console.init-cluster.recycle-empty-interconnected`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.repositories.init_cluster.Cluster.get_rke_cluster_exclude_integrated`
- 代码路径: `console/repositories/init_cluster.py`
- 测试路径: `console/tests/init_cluster_test.py::ClusterRepositoryTests.test_get_rke_cluster_exclude_integrated_recycles_blank_cluster`

### 将 cmd 和 args Kubernetes 属性规范化为 YAML 数组

- Capability ID: `console.k8s-attribute.cmd-args-yaml`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.k8s_attribute.ComponentK8sAttributeService.create_k8s_attribute`
- 代码路径: `console/services/k8s_attribute.py`
- 测试路径: `console/tests/k8s_attribute_service_test.py::ComponentK8sAttributeServiceTests`

### K8s属性创建输入校验

- Capability ID: `console.k8s-attribute.create-payload-validation`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.k8s_attribute.ComponentK8sAttributeService.create_k8s_attribute`
- 代码路径: `console/services/k8s_attribute.py`
- 测试路径: `console/tests/k8s_attribute_input_validation_test.py::K8sAttributeInputValidationTests`

### Console 与 region 组件 K8s 属性幂等同步

- Capability ID: `console.k8s-attribute.upsert-region-sync`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.k8s_attribute.ComponentK8sAttributeService`
- 代码路径: `console/services/k8s_attribute.py`
- 测试路径: `console/tests/k8s_attribute_service_test.py`

### 将用户名规范化为合法的 Kubernetes 命名空间名

- Capability ID: `console.k8s-namespace.normalize-user-prefix`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.validation.normalize_name_for_k8s_namespace`
- 代码路径: `console/utils/validation.py`
- 测试路径: `console/tests/utils/validation_test.py::NamespaceNormalizationTests.test_normalize_name_for_k8s_namespace`

### CRD cascade deletion synchronizes Console metadata

- Capability ID: `console.k8s-resource.crd-cascade-delete`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.k8s_resource.ComponentK8sResourceService.batch_delete_k8s_resource`
- 代码路径: `console/services/k8s_resource.py`
- 测试路径: `console/tests/k8s_resource_service_test.py::K8sResourceDeletionServiceTest`

### Application Kubernetes resource reconcile endpoint

- Capability ID: `console.k8s-resource.reconcile-endpoint`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `POST /console/teams/{team}/groups/{app}/k8s-resources/reconcile`
- 代码路径: `console/views/k8s_resource.py`, `console/urls/__init__.py`
- 测试路径: `console/tests/k8s_resource_service_test.py::K8sResourceViewTest`

### KubeBlocks 集群请求携带 app id 以支持资源统计

- Capability ID: `console.kubeblocks.app-resource-statistics`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.kubeblocks_service.KubeBlocksService._build_cluster_request`
- 代码路径: `console/services/kubeblocks_service.py`
- 测试路径: `console/tests/kubeblocks_cluster_validation_test.py::KubeBlocksCreateFlowTests.test_build_cluster_request_includes_app_id_for_resource_statistics`

### 使用 KubeBlocks 备份仓库前校验就绪状态

- Capability ID: `console.kubeblocks.backup-repo.ready-guard`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.kubeblocks_service.KubeBlocksService.ensure_backup_repo_ready_for_use`
- 代码路径: `console/services/kubeblocks_service.py`
- 测试路径: `console/tests/kubeblocks_backup_repo_test.py::KubeBlocksBackupRepoServiceTests.test_ensure_backup_repo_ready_for_use_rejects_prechecking_repo`, `console/tests/kubeblocks_backup_repo_test.py::KubeBlocksBackupRepoServiceTests.test_ensure_backup_repo_ready_for_use_accepts_ready_repo`, `console/tests/kubeblocks_backup_repo_test.py::KubeBlocksBackupRepoServiceTests.test_ensure_backup_repo_ready_for_use_rejects_missing_live_repo`, `console/tests/kubeblocks_cluster_validation_test.py::KubeBlocksCreateFlowTests.test_create_cluster_returns_backup_repo_not_ready_message`

### 创建团队 KubeBlocks 备份仓库

- Capability ID: `console.kubeblocks.backup-repo.team-create`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.kubeblocks_service.KubeBlocksService.create_backup_repo`
- 代码路径: `console/services/kubeblocks_service.py`
- 测试路径: `console/tests/kubeblocks_backup_repo_test.py::KubeBlocksBackupRepoServiceTests.test_create_backup_repo_prefixes_namespace_and_does_not_store_secret_values`, `console/tests/kubeblocks_backup_repo_test.py::KubeBlocksBackupRepoServiceTests.test_create_backup_repo_defaults_to_prechecking_when_region_phase_is_empty`, `console/tests/kubeblocks_backup_repo_test.py::KubeBlocksBackupRepoServiceTests.test_create_backup_repo_rejects_existing_region_repo_name_even_if_deleted`

### 删除团队 KubeBlocks 备份仓库

- Capability ID: `console.kubeblocks.backup-repo.team-delete`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.kubeblocks_service.KubeBlocksService.delete_backup_repo`
- 代码路径: `console/services/kubeblocks_service.py`
- 测试路径: `console/tests/kubeblocks_backup_repo_test.py::KubeBlocksBackupRepoServiceTests.test_delete_backup_repo_shows_clear_message_when_in_use`

### 列出团队 KubeBlocks 备份仓库并合并实时状态

- Capability ID: `console.kubeblocks.backup-repo.team-list`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.kubeblocks_service.KubeBlocksService.get_team_backup_repos`
- 代码路径: `console/services/kubeblocks_service.py`
- 测试路径: `console/tests/kubeblocks_backup_repo_test.py::KubeBlocksBackupRepoServiceTests.test_list_backup_repos_merges_live_status_from_region`, `console/tests/kubeblocks_backup_repo_test.py::KubeBlocksBackupRepoServiceTests.test_list_backup_repos_keeps_failed_live_status`, `console/tests/kubeblocks_backup_repo_test.py::KubeBlocksBackupRepoServiceTests.test_list_backup_repos_marks_missing_when_region_resource_disappears`

### 校验 KubeBlocks 备份仓库团队归属

- Capability ID: `console.kubeblocks.backup-repo.team-ownership`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.kubeblocks_service.KubeBlocksService.ensure_backup_repo_belongs_to_team`
- 代码路径: `console/services/kubeblocks_service.py`
- 测试路径: `console/tests/kubeblocks_backup_repo_test.py::KubeBlocksBackupRepoServiceTests.test_ensure_backup_repo_belongs_to_team_rejects_other_team_repo`

### 校验 KubeBlocks 集群资源请求

- Capability ID: `console.kubeblocks.cluster-resource-validation`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.kubeblocks_service.KubeBlocksService.validate_cluster_params`
- 代码路径: `console/services/kubeblocks_service.py`
- 测试路径: `console/tests/kubeblocks_cluster_validation_test.py::KubeBlocksClusterValidationTests`

### 创建 KubeBlocks 组件时同步连接凭据

- Capability ID: `console.kubeblocks.create-credential-sync`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.kubeblocks_service.KubeBlocksService.create_complete_kubeblocks_component`
- 代码路径: `console/services/kubeblocks_service.py`
- 测试路径: `console/tests/kubeblocks_cluster_validation_test.py::KubeBlocksCreateFlowTests`

### 代理旧版语言包上传接口

- Capability ID: `console.lang-version.proxy-upload`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.enterprise.UploadLongVersion.post`
- 代码路径: `console/views/enterprise.py`, `console/urls/__init__.py`
- 测试路径: `console/tests/lang_version_proxy_test.py::UploadLongVersionProxyViewTests`

### 默认控制台日志过滤调试噪音

- Capability ID: `console.logging.default-no-debug-noise`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `other`
- 业务入口: `goodrain_web.settings.LOGGING`
- 代码路径: `goodrain_web/settings.py`, `goodrain_web/log_formatter.py`
- 测试路径: `console/tests/logging_config_test.py::LoggingConfigTests.test_default_logger_level_defaults_to_info`, `console/tests/logging_config_test.py::LoggingConfigTests.test_ip_formatter_uses_record_level_name`

### 保留脱敏异常链与堆栈并兼容原日志格式

- Capability ID: `console.logging.safe-exception-traceback`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `other`
- 业务入口: `goodrain_web.log_formatter.IPFormatter.format`
- 代码路径: `goodrain_web/log_formatter.py`
- 测试路径: `console/tests/logging_config_test.py::SafeExceptionLoggingTests`

### Login security admin API

- Capability ID: `console.login-security.admin-api`
- 状态: `retired`
- 测试类型: `integration`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.login_security.LoginSecurityConfigView`
- 代码路径: `console/views/login_security.py`, `console/serializers/login_security.py`
- 测试路径: `console/tests/login_security_view_test.py::LoginSecurityConfigViewTests`

### Login security configuration

- Capability ID: `console.login-security.configuration`
- 状态: `retired`
- 测试类型: `unit`
- 接口类型: `service_method`
- 业务入口: `console.services.login_security_service.LoginSecurityConfigService`
- 代码路径: `console/services/login_security_service.py`
- 测试路径: `console/tests/login_security_service_test.py::LoginSecurityConfigServiceTests`

### Login failure lockout

- Capability ID: `console.login-security.failure-lock`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `service_method`
- 业务入口: `console.services.login_security_service.LoginAttemptService`
- 代码路径: `console/services/login_security_service.py`
- 测试路径: `console/tests/login_attempt_service_test.py::LoginAttemptServiceTests`

### Login CAPTCHA and lock enforcement

- Capability ID: `console.login-security.login-enforcement`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.jwt_token_view.JWTTokenView`
- 代码路径: `console/views/jwt_token_view.py`, `console/serializer.py`, `console/captcha/captcha_code.py`
- 测试路径: `console/tests/jwt_token_view_test.py::JWTTokenViewSecurityTests`

### Plugin-backed login security configuration

- Capability ID: `console.login-security.plugin-configuration`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.login_security_service.LoginSecurityConfigService`
- 代码路径: `console/services/login_security_service.py`, `console/views/logos.py`
- 测试路径: `console/tests/login_security_service_test.py::LoginSecurityConfigServiceTests`

### 登录来源地址遵循请求来源与路由模式

- Capability ID: `console.login.source-url`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `GET /console/checksource`
- 代码路径: `console/views/user.py`
- 测试路径: `console/tests/check_source_view_test.py::CheckSourceViewTests`

### 按发布范围和团队检查应用市场模板重名

- Capability ID: `console.market-app.create-template-scope-name`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.market_app_service.MarketAppService.create_rainbond_app`
- 代码路径: `console/services/market_app_service.py`
- 测试路径: `console/tests/market_app_service_test.py::MarketAppServiceCreateRainbondAppTests`

### 删除应用市场应用版本

- Capability ID: `console.market-app.delete-version-endpoint`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.center_pool.apps.AppVersionUDView.delete`
- 代码路径: `console/views/center_pool/apps.py`
- 测试路径: `console/tests/market_app_service_test.py::CenterPoolAppVersionViewTests`

### 应用市场安装使用平台默认存储类

- Capability ID: `console.market-app.install-default-storage-class`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.market_app.new_components.NewComponents._template_to_volumes`
- 代码路径: `console/services/app_config/volume_service.py`, `console/services/market_app/new_components.py`, `console/services/market_app_service.py`
- 测试路径: `console/tests/market_app_storage_test.py::MarketAppDefaultStorageClassTests.test_resolve_market_default_volume_type_prefers_configured_storage_class`, `console/tests/market_app_storage_test.py::MarketAppDefaultStorageClassTests.test_template_to_volumes_uses_configured_default_storage_class`

### 市场发布和安装保留不限制资源

- Capability ID: `console.market-app.install-unlimited-resources`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.share_services.ShareService.query_share_service_info / console.services.market_app.new_components.NewComponents._template_to_component / console.services.market_app_service.MarketAppService.__init_component_from_market_app / console.services.app_import_and_export_service.AppImportService.__normalize_import_component_template`
- 代码路径: `console/services/share_services.py`, `console/services/market_app/new_components.py`, `console/services/market_app_service.py`, `console/services/app_import_and_export_service.py`
- 测试路径: `console/tests/service_share_test.py::ShareServiceQueryResourceLimitTestCase.test_query_share_service_info_preserves_unlimited_resource_limits`, `console/tests/market_app_update_components_test.py::MarketAppNewComponentsResourceLimitTests.test_template_to_component_preserves_explicit_unlimited_cpu_and_memory`, `console/tests/market_app_service_test.py::MarketAppServiceResourceLimitTests.test_init_component_from_market_app_preserves_explicit_unlimited_cpu_and_memory`, `console/tests/app_import_and_export_service_test.py::AppImportServiceMetadataTestCase.test_save_enterprise_import_info_preserves_explicit_unlimited_resources`

### 忽略组件 K8s 属性模板元数据

- Capability ID: `console.market-app.k8s-attribute-extra-fields`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.market_app.component.Component._update_component_k8s_attributes`
- 代码路径: `console/services/market_app/component.py`
- 测试路径: `console/tests/market_app_component_test.py::MarketAppComponentPortTests.test_update_k8s_attribute_ignores_template_metadata_fields`

### 离线模式检测本地快照升级

- Capability ID: `console.market-app.local-snapshot-offline-upgrade`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.market_app_service.MarketAppService.get_market_apps_in_app`
- 代码路径: `console/services/market_app_service.py`
- 测试路径: `console/tests/market_app_service_test.py::MarketAppServiceOfflineUpgradeTests::test_local_snapshot_offline_upgrade_is_detected`, `console/tests/market_app_service_test.py::MarketAppServiceOfflineUpgradeTests::test_local_snapshot_versions_still_use_local_repository_when_offline`

### 手动构建保留应用市场端口别名

- Capability ID: `console.market-app.manual-build-preserves-port-alias`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.app_actions.app_deploy.AppDeployService.deploy / MarketService.update_port_data`
- 代码路径: `console/services/app_actions/app_deploy.py`
- 测试路径: `console/tests/app_deploy_test.py::MarketServiceBuildBoundaryRegressionTests`

### 应用模板环境变量同步前转换为字符串

- Capability ID: `console.market-app.normalize-template-env-values`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.market_app.new_components.NewComponents._template_to_envs`
- 代码路径: `console/services/market_app/new_components.py`
- 测试路径: `console/tests/test_none_group_envs.py::TemplateToEnvsNoneProcessingTests::test_numeric_inner_port_values_are_strings_for_region_sync`, `console/tests/test_none_group_envs.py::TemplateToEnvsNoneProcessingTests::test_numeric_outer_port_values_are_strings_for_region_sync`

### 导入应用端口保存后再创建 TCP 访问策略

- Capability ID: `console.market-app.persist-ports-before-tcp-rules`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.market_app_service.MarketAppService.install_service`
- 代码路径: `console/services/market_app_service.py`
- 测试路径: `console/tests/market_app_service_test.py::MarketAppServicePortPersistenceTests::test_save_outer_tcp_ports_creates_gateway_rules_after_persisting_ports`

### 组件库更新保留组件身份及升级历史

- Capability ID: `console.market-app.preserve-component-history`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.repositories.service_repo.ServiceRepo.bulk_update`
- 代码路径: `console/repositories/service_repo.py`, `console/services/market_app/new_app.py`
- 测试路径: `console/tests/app_version_test.py::MarketComponentHistoryPreservationTests`

### 市场恢复在存储类型回退时保留卷容量

- Capability ID: `console.market-app.restore-preserves-volume-capacity-on-storage-fallback`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.market_app.new_components.NewComponents._template_to_volumes`
- 代码路径: `console/services/market_app/new_components.py`, `console/services/app_config/volume_service.py`
- 测试路径: `console/tests/market_app_storage_test.py::MarketAppDefaultStorageClassTests.test_template_to_volumes_preserves_capacity_when_storage_type_changes`

### resolve_market_restore_volume_settings 在存储类型变化时保留容量

- Capability ID: `console.market-app.restore-volume-capacity-helper`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app_config.volume_service.AppVolumeService.resolve_market_restore_volume_settings`
- 代码路径: `console/services/app_config/volume_service.py`
- 测试路径: `console/tests/market_app_storage_test.py::MarketAppDefaultStorageClassTests.test_resolve_market_restore_volume_settings_preserves_capacity_when_storage_type_changes`

### Skip default domain creation for gray market installs

- Capability ID: `console.market-app.skip-default-domain-for-gray-install`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.market_app_service.MarketAppService.__save_port`
- 代码路径: `console/services/market_app_service.py`
- 测试路径: `console/tests/market_app_service_test.py::MarketAppServicePortPersistenceTests.test_save_outer_port_skips_default_domain_for_gray_install`

### Market App Upgrade Share Image Fallback

- Capability ID: `console.market-app.upgrade-share-image-fallback`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.market_app.update_components`
- 代码路径: `console/services/market_app/update_components.py`
- 测试路径: `console/tests/market_app_update_components_test.py::MarketAppUpdateComponentsCompatibilityTests.test_create_update_components_falls_back_to_image_when_share_image_missing`

### 应用市场版本按新到旧排序

- Capability ID: `console.market-app.version-order-desc`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.market_app_service.MarketAppService._patch_rainbond_app_versions`
- 代码路径: `console/services/market_app_service.py`
- 测试路径: `console/tests/market_app_service_test.py::MarketAppVersionOrderingTests`

### 市场应用安装从 VM 模板生成磁盘导入配置

- Capability ID: `console.market-app.vm-disk-imports-from-template`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.market_app.new_components.NewComponents._template_to_k8s_attributes`
- 代码路径: `console/services/market_app/new_components.py`
- 测试路径: `console/tests/market_app_update_components_test.py::MarketAppNewComponentsVMK8sAttrsTests.test_template_to_k8s_attributes_backfills_vm_runtime_attrs_from_vm_block`

### 虚拟机平台异常时禁止安装虚拟机模板

- Capability ID: `console.market-app.vm-runtime-status-guard`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.market_app_service.MarketAppService.install_app`
- 代码路径: `console/services/market_app_service.py`, `console/services/app_version_service.py`
- 测试路径: `console/tests/market_app_service_test.py::MarketAppServiceVMGuardTests`

### 从应用模板创建虚拟机时使用动态 Pod IP

- Capability ID: `console.market-app.vm-template-dynamic-pod-ip`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.market_app.new_components.NewComponents._template_to_k8s_attributes`
- 代码路径: `console/services/market_app/new_components.py`
- 测试路径: `console/tests/market_app_update_components_test.py::MarketAppNewComponentsVMK8sAttrsTests.test_template_to_k8s_attributes_drops_fixed_pod_ip_for_vm`

### 批量构建市场组件时保留模板更新时间

- Capability ID: `console.market-build.template-update-time`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app_actions.app_manage.AppManageService.deploy_services_info`
- 代码路径: `console/services/app_actions/app_manage.py`
- 测试路径: `console/tests/app_manage_test.py::AppManageMarketBuildPreferenceTests.test_deploy_market_component_uses_version_update_time_after_loading_template_json`

### 将 401 应用市场错误转换为缺少 token 的服务异常

- Capability ID: `console.market-client.auth-missing`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.restful_client.apiException`
- 代码路径: `console/utils/restful_client.py`
- 测试路径: `console/tests/utils/restful_client_test.py::RestfulClientApiExceptionTests.test_api_exception_401`

### 将通用 4xx 应用市场错误转换为参数错误响应

- Capability ID: `console.market-client.bad-request`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.restful_client.apiException`
- 代码路径: `console/utils/restful_client.py`
- 测试路径: `console/tests/utils/restful_client_test.py::RestfulClientApiExceptionTests.test_api_exception_generic_4xx`

### 使用默认回退 host 创建应用市场客户端

- Capability ID: `console.market-client.default-host`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.restful_client.get_market_client`
- 代码路径: `console/utils/restful_client.py`
- 测试路径: `console/tests/utils/restful_client_test.py::RestfulClientFactoryTests.test_get_market_client_uses_default_host`

### 将应用市场客户端反序列化失败转换为服务异常

- Capability ID: `console.market-client.deserialize-error`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.restful_client.apiException`
- 代码路径: `console/utils/restful_client.py`
- 测试路径: `console/tests/utils/restful_client_test.py::RestfulClientApiExceptionTests.test_api_exception_value_error`

### 使用显式 host 和认证头创建应用市场客户端

- Capability ID: `console.market-client.host-config`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.restful_client.get_market_client`
- 代码路径: `console/utils/restful_client.py`
- 测试路径: `console/tests/utils/restful_client_test.py::RestfulClientFactoryTests.test_get_market_client_uses_explicit_host`

### 将 404 应用市场错误转换为资源不存在异常

- Capability ID: `console.market-client.not-found`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.restful_client.apiException`
- 代码路径: `console/utils/restful_client.py`
- 测试路径: `console/tests/utils/restful_client_test.py::RestfulClientApiExceptionTests.test_api_exception_404`

### 将 403 应用市场错误转换为商店权限异常

- Capability ID: `console.market-client.permission-denied`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.restful_client.apiException`
- 代码路径: `console/utils/restful_client.py`
- 测试路径: `console/tests/utils/restful_client_test.py::RestfulClientApiExceptionTests.test_api_exception_403`

### 将通用 5xx 应用市场错误转换为兜底服务异常

- Capability ID: `console.market-client.server-error`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.restful_client.apiException`
- 代码路径: `console/utils/restful_client.py`
- 测试路径: `console/tests/utils/restful_client_test.py::RestfulClientApiExceptionTests.test_api_exception_generic_5xx`

### Market App Model Versions Local

- Capability ID: `console.market.app-model-versions-local`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.market.app-model-versions-local]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_query_app_model_versions_for_local_returns_versions`

### Market Cloud App Models

- Capability ID: `console.market.cloud-app-models`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.market.cloud-app-models]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_query_cloud_app_models_returns_market_templates`

### Market Cloud Markets

- Capability ID: `console.market.cloud-markets`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.market.cloud-markets]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_query_cloud_markets_returns_market_list`

### Market Install App Model Cloud

- Capability ID: `console.market.install-app-model-cloud`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.market.install-app-model-cloud]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_install_app_model_for_cloud_calls_market_app_service`

### Market Local App Models

- Capability ID: `console.market.local-app-models`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.market.local-app-models]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_query_local_app_models_returns_paginated_templates`

### AI Engine 安全 Region 客户端

- Capability ID: `console.mcp.ai-engine-region-client`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `service_method`
- 业务入口: `www.apiclient.regionapi.RegionInvokeApi.request_plugin_backend`
- 代码路径: `www/apiclient/regionapi.py`
- 测试路径: `console/tests/ai_engine_region_client_test.py::AIEngineRegionClientTests`

### AI Engine MCP 安全边界

- Capability ID: `console.mcp.ai-engine-security`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.ai_engine_service.AIEngineProxyService`
- 代码路径: `console/services/ai_engine_service.py`, `console/services/rainskills_audit_service.py`
- 测试路径: `console/tests/mcp_ai_engine_security_test.py::AIEngineSecurityAndResponseTests`

### AI Engine MCP 代理服务

- Capability ID: `console.mcp.ai-engine-service`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `service_method`
- 业务入口: `console.services.ai_engine_service.AIEngineProxyService`
- 代码路径: `console/services/ai_engine_service.py`
- 测试路径: `console/tests/mcp_ai_engine_service_test.py::AIEngineProxyServiceTests`

### AI Engine MCP 工具目录契约

- Capability ID: `console.mcp.ai-engine-tool-catalog`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `service_method`
- 业务入口: `console.services.mcp_ai_engine_tools.MCPAIEngineTools`
- 代码路径: `console/services/mcp_ai_engine_tools.py`, `console/services/mcp_query_service.py`, `console/services/rainskills_tool_audit_policy.py`
- 测试路径: `console/tests/mcp_ai_engine_tools_test.py::MCPAIEngineToolContractTests`

### MCP 应用健康总览工具

- Capability ID: `console.mcp.app-health-overview`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.mcp.app-health-overview]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_health_overview_test.py`

### Preserve omitted config file update content

- Capability ID: `console.mcp.config-file-update-content`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.mcp_query_service.MCPQueryService.manage_component_storage`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_config_file_update_test.py::MCPConfigFileUpdateTests`

### MCP 环境变量多源冲突检测工具

- Capability ID: `console.mcp.env-conflicts`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.mcp.env-conflicts]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_env_conflicts_test.py`

### 通过 HTTP 关闭 MCP 会话

- Capability ID: `console.mcp.http-delete-session`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.mcp_query.MCPQueryHTTPView.delete`
- 代码路径: `console/views/mcp_query.py`
- 测试路径: `console/tests/mcp_query_view_test.py::MCPQuerySSEViewTests.test_http_delete_accepts_valid_session_token`

### MCP HTTP 接口对过期 JWT 返回 401

- Capability ID: `console.mcp.http-expired-jwt`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.mcp_query.MCPQueryHTTPView.post`
- 代码路径: `console/views/mcp_query.py`
- 测试路径: `console/tests/mcp_query_view_test.py::MCPQuerySSEViewTests.test_http_post_returns_401_for_expired_jwt`

### 通过 HTTP 初始化 MCP 会话

- Capability ID: `console.mcp.http-initialize`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.mcp_query.MCPQueryHTTPView.post`
- 代码路径: `console/views/mcp_query.py`
- 测试路径: `console/tests/mcp_query_view_test.py::MCPQuerySSEViewTests.test_http_initialize_returns_json_and_session_header`

### Mcp Http Tools List With Auth

- Capability ID: `console.mcp.http-tools-list-with-auth`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.mcp_query.MCPQueryHTTPView`
- 代码路径: `console/views/mcp_query.py`
- 测试路径: `console/tests/mcp_query_view_test.py::MCPQuerySSEViewTests.test_http_post_tools_list_allows_authenticated_request_without_session_header`

### 通过 HTTP 端点以 SSE 返回工具列表

- Capability ID: `console.mcp.http-tools-sse`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.mcp_query.MCPQueryHTTPView.post`
- 代码路径: `console/views/mcp_query.py`
- 测试路径: `console/tests/mcp_query_view_test.py::MCPQuerySSEViewTests.test_http_post_can_return_sse_message_response`

### MCP 工具对缺参/查无组件返回清晰原因

- Capability ID: `console.mcp.input-validation-contract`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.mcp_query_service.call_tool`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_error_contract_test.py::MCPComponentContextErrorTests.test_missing_service_id_returns_invalid_input`, `console/tests/mcp_query_error_contract_test.py::MCPComponentContextErrorTests.test_unknown_component_returns_not_found`

### 打开兼容模式的 SSE MCP 端点

- Capability ID: `console.mcp.legacy-sse-endpoint`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.mcp_query.MCPQuerySSEView.get`
- 代码路径: `console/views/mcp_query.py`
- 测试路径: `console/tests/mcp_query_view_test.py::MCPQuerySSEViewTests.test_get_returns_endpoint_event_for_legacy_sse_clients`

### MCP operate_app/upgrade_app 返回操作事件 ID

- Capability ID: `console.mcp.operation-event-ids`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.mcp.operation-event-ids]`
- 代码路径: `console/services/mcp_query_service.py`, `console/services/upgrade_services.py`
- 测试路径: `console/tests/mcp_query_operation_event_ids_test.py`

### MCP 操作失败分类器

- Capability ID: `console.mcp.operation-failure-classifier`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `package_function`
- 业务入口: `console.services.mcp_failure_classifier.classify_failure`
- 代码路径: `console/services/mcp_failure_classifier.py`
- 测试路径: `console/tests/mcp_failure_classifier_test.py`

### MCP 操作失败上下文工具

- Capability ID: `console.mcp.operation-failure-context`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.mcp.operation-failure-context]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_failure_context_test.py`

### 平台插件 MCP 工具

- Capability ID: `console.mcp.platform-plugin-tools`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `service_method`
- 业务入口: `console.services.mcp_platform_plugin_tools.MCPPlatformPluginTools`
- 代码路径: `console/services/mcp_platform_plugin_tools.py`, `console/services/platform_plugin_service.py`
- 测试路径: `console/tests/mcp_platform_plugin_tools_test.py::MCPPlatformPluginToolContractTests`

### 向 SSE 会话投递 MCP 消息

- Capability ID: `console.mcp.post-message`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.mcp_query.MCPQueryMessageView.post`
- 代码路径: `console/views/mcp_query.py`
- 测试路径: `console/tests/mcp_query_view_test.py::MCPQuerySSEViewTests.test_post_message_enqueues_initialize_response_on_sse_stream`

### Generate MCP snapshot from actual public runtime tool names

- Capability ID: `console.mcp.runtime-tool-name-snapshot`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `scripts.export_mcp_tools.collect_tools`
- 代码路径: `scripts/export_mcp_tools.py`, `contracts/mcp-tools.json`
- 测试路径: `console/tests/source_maven_dockerfile_selection_test.py::MavenRootDockerfileSelectionTests::test_contract_snapshot_matches_full_runtime_tools_and_expected_filtering`

### MCP 响应中递归序列化嵌套 SDK 模型

- Capability ID: `console.mcp.serialize-nested-sdk-models`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `other`
- 业务入口: `console.services.mcp_query_service.MCPQueryService._serialize_model_item`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceSerializeModelItemTests.test_serialize_model_item_recurses_into_dict_values`, `console/tests/mcp_query_service_test.py::MCPQueryServiceSerializeModelItemTests.test_serialize_model_item_handles_object_with_nested_sdk_attribute`

### Mcp Structured Tool Error

- Capability ID: `console.mcp.structured-tool-error`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.mcp_query.MCPQueryHTTPView`
- 代码路径: `console/views/mcp_query.py`
- 测试路径: `console/tests/mcp_query_view_test.py::MCPQuerySSEViewTests.test_http_tool_error_includes_structured_validation_details`

### 任意 MCP 工具失败均返回可解析错误

- Capability ID: `console.mcp.tool-error-fallback`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.mcp_query.MCPQueryRPCMixin._dispatch_rpc`
- 代码路径: `console/views/mcp_query.py`
- 测试路径: `console/tests/mcp_query_error_contract_test.py::MCPToolErrorDispatchTests.test_generic_tool_exception_is_returned_as_parseable_error`, `console/tests/mcp_query_error_contract_test.py::MCPToolErrorDispatchTests.test_region_style_exception_maps_status_and_extracts_message`

### MCP 构建/部署就绪等待工具

- Capability ID: `console.mcp.wait-for-build-completion`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.mcp.wait-for-build-completion]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_wait_build_test.py`

### 拒绝不完整的多组件检测结果

- Capability ID: `console.multi-app.incomplete-detection-guard`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.multi_app_service.MultiAppService.create_services`
- 代码路径: `console/services/multi_app_service.py`
- 测试路径: `console/tests/multi_app_service_test.py::MultiAppServiceTests`

### Ns Resource Batch Create

- Capability ID: `console.ns-resource.batch-create`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.team_resources`
- 代码路径: `console/views/team_resources.py`
- 测试路径: `console/tests/team_resources_test.py::NsResourceDetailViewTestCase.test_post_preserves_partial_success_status_and_payload`

### 通过 YAML 更新命名空间资源

- Capability ID: `console.ns-resource.update`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.team_resources.NsResourceDetailView.put`
- 代码路径: `console/views/team_resources.py`, `www/apiclient/regionapi.py`
- 测试路径: `console/tests/team_resources_test.py::NsResourceDetailViewTestCase.test_put_accepts_yaml_media_type_and_forwards_raw_body`, `console/tests/team_resources_test.py::RegionInvokeApiNsResourceTestCase.test_put_tenant_ns_resource_preserves_custom_content_type`

### Auth0 控制台登录集成

- Capability ID: `console.oauth.auth0-console-integration`
- 状态: `active`
- 测试类型: `integration`
- 接口类型: `workflow`
- 业务入口: `console.views.oauth_identity.OAuthIdentityLogin`
- 代码路径: `console/utils/oauth/auth0_api.py`, `console/views/oauth_identity.py`
- 测试路径: `console/tests/utils/auth0_api_test.py::Auth0ConsoleIntegrationTests`

### 验证 Auth0 OIDC 身份与令牌

- Capability ID: `console.oauth.auth0-oidc`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `service_method`
- 业务入口: `console.utils.oauth.auth0_api.Auth0Api.exchange_identity`
- 代码路径: `console/utils/oauth/auth0_api.py`, `console/utils/oauth/oauth_types.py`
- 测试路径: `console/tests/utils/auth0_api_test.py::Auth0ApiTests`

### 自定义 OAuth 2.0 服务地址与自定义路径授权登录

- Capability ID: `console.oauth.custom-oauth2`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `service_method`
- 业务入口: `console.utils.oauth.custom_api.CustomOAuth2Api.get_user_info`
- 代码路径: `console/utils/oauth/custom_api.py`, `console/utils/oauth/oauth_types.py`
- 测试路径: `console/tests/utils/custom_oauth_api_test.py::CustomOAuth2ApiTests`

### 自定义 OAuth 端点路径在创建、编辑与启停操作中的持久化保持

- Capability ID: `console.oauth.custom-oauth2-repo`
- 状态: `active`
- 测试类型: `integration`
- 接口类型: `dao_method`
- 业务入口: `console.repositories.oauth_repo.OAuthRepo.create_or_update_oauth_services`
- 代码路径: `console/repositories/oauth_repo.py`, `console/utils/oauth/custom_api.py`
- 测试路径: `console/tests/utils/custom_oauth_api_test.py::CustomOAuthRepoPersistenceTests`

### 飞书控制台登录绑定及可信企业邮箱建号

- Capability ID: `console.oauth.feishu-console-integration`
- 状态: `active`
- 测试类型: `integration`
- 接口类型: `workflow`
- 业务入口: `console.views.oauth_identity.OAuthIdentityComplete.post`
- 代码路径: `console/utils/oauth/feishu_api.py`, `console/views/oauth_identity.py`, `console/services/oauth_identity_accounts.py`
- 测试路径: `console/tests/utils/feishu_api_test.py::FeishuConsoleIntegrationTests`

### 飞书固定端点认证和企业身份校验

- Capability ID: `console.oauth.feishu-oauth`
- 状态: `active`
- 测试类型: `integration`
- 接口类型: `package_function`
- 业务入口: `console.utils.oauth.feishu_api.FeishuApi.exchange_identity`
- 代码路径: `console/utils/oauth/feishu_api.py`
- 测试路径: `console/tests/utils/feishu_api_test.py::FeishuApiTests`

### 可信 GitLab OAuth 首次登录自动创建普通用户

- Capability ID: `console.oauth.gitlab-auto-provisioning`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.oauth_user_provisioning.provision_gitlab_user`
- 代码路径: `console/services/oauth_user_provisioning.py`, `console/services/oauth_service.py`, `console/repositories/oauth_repo.py`, `console/views/oauth.py`, `console/management/commands/repair_legacy_schema.py`, `console/utils/oauth_migration_repair.py`
- 测试路径: `console/tests/oauth_auto_provisioning_test.py`, `console/tests/oauth_compound_migration_test.py::OAuthCompoundMigrationTests`

### 规范化 GitLab OAuth Webhook 地址

- Capability ID: `console.oauth.gitlab-webhook-url`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.utils.oauth.gitlab_api.GitlabApiV4.create_hook`
- 代码路径: `console/utils/oauth/gitlab_api.py`
- 测试路径: `console/tests/utils/gitlab_api_test.py::GitlabApiV4WebhookTests.test_create_hook_adds_https_scheme_to_bare_host`, `console/tests/utils/gitlab_api_test.py::GitlabApiV4WebhookTests.test_create_hook_supports_protocol_relative_host`, `console/tests/utils/gitlab_api_test.py::GitlabApiV4WebhookTests.test_create_hook_preserves_scheme_and_normalizes_slashes`

### 外部身份显式绑定及普通用户自动建号

- Capability ID: `console.oauth.identity-accounts`
- 状态: `active`
- 测试类型: `integration`
- 接口类型: `service_method`
- 业务入口: `console.services.oauth_identity_accounts.resolve_identity_account`
- 代码路径: `console/services/oauth_identity_accounts.py`
- 测试路径: `console/tests/oauth_identity_accounts_test.py`

### Configure platform identity providers securely

- Capability ID: `console.oauth.identity-config`
- 状态: `active`
- 测试类型: `integration`
- 接口类型: `workflow`
- 业务入口: `console.services.oauth_identity_config.normalize_identity_config`
- 代码路径: `console/services/oauth_identity_config.py`, `console/repositories/oauth_repo.py`, `console/views/oauth.py`, `console/services/config_service.py`
- 测试路径: `console/tests/oauth_identity_config_test.py`

### 浏览器绑定的一次性身份登录流程

- Capability ID: `console.oauth.identity-flow`
- 状态: `active`
- 测试类型: `integration`
- 接口类型: `workflow`
- 业务入口: `console.services.oauth_identity_flow.complete_identity`
- 代码路径: `console/services/oauth_identity_flow.py`, `console/views/oauth_identity.py`, `console/urls/__init__.py`
- 测试路径: `console/tests/oauth_identity_flow_test.py`

### 身份认证出站请求固定公共 TLS 地址

- Capability ID: `console.oauth.identity-http`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `package_function`
- 业务入口: `console.utils.oauth.identity_http.request_json`
- 代码路径: `console/utils/oauth/identity_http.py`
- 测试路径: `console/tests/utils/identity_http_test.py::IdentityHTTPTests`

### 新身份源禁止进入旧认证绑定流程

- Capability ID: `console.oauth.identity-legacy-guard`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.views.oauth.UserOAuthLink.post`
- 代码路径: `console/views/oauth.py`, `console/services/oauth_service.py`
- 测试路径: `console/tests/oauth_identity_flow_test.py`

### Upgrade identity storage without losing legacy data

- Capability ID: `console.oauth.identity-schema`
- 状态: `active`
- 测试类型: `integration`
- 接口类型: `workflow`
- 业务入口: `console.management.commands.migrate_oauth_identity_schema.migrate_oauth_identity_schema`
- 代码路径: `console/models/main.py`, `console/management/commands/migrate_oauth_identity_schema.py`, `entrypoint.sh`
- 测试路径: `console/tests/oauth_identity_schema_test.py`

### 创建 OAuth helper 实例并绑定服务与用户上下文

- Capability ID: `console.oauth.instance-create`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.oauth.oauth_types.get_oauth_instance`
- 代码路径: `console/utils/oauth/oauth_types.py`
- 测试路径: `console/tests/utils/oauth_types_test.py::OAuthTypeTests.test_get_oauth_instance`

### 返回基础与 git OAuth helper 的能力标记

- Capability ID: `console.oauth.kind-flags`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.oauth.base.git_oauth.GitOAuth2Interface.is_git_oauth`
- 代码路径: `console/utils/oauth/base/git_oauth.py`
- 测试路径: `console/tests/utils/oauth_base_test.py::OAuthBaseTests.test_oauth_kind_flags`

### OAuth Access Key 缺失时按预期回退仓库地址

- Capability ID: `console.oauth.missing-access-key-fallback`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app_actions.app_manage.AppManageService.deploy_services_info`
- 代码路径: `console/services/app_actions/app_manage.py`
- 测试路径: `console/tests/app_manage_test.py::AppManageBatchActionDeployEventTests.test_deploy_info_falls_back_without_error_log_when_oauth_access_key_is_missing`

### OAuth 配置名称按企业公共与个人范围隔离

- Capability ID: `console.oauth.name-scope`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `POST /console/enterprise/{enterprise_id}/oauth/oauth-services`
- 代码路径: `console/models/main.py`, `console/repositories/oauth_repo.py`, `console/management/commands/migrate_oauth_name_scope.py`, `entrypoint.sh`, `console/views/oauth.py`
- 测试路径: `console/tests/oauth_name_scope_test.py`

### Git OAuth 重新授权与安全账号换绑

- Capability ID: `console.oauth.reauthorization`
- 状态: `active`
- 测试类型: `integration`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.oauth.OAuthServerUserAuthorize.post`
- 代码路径: `console/views/oauth.py`, `console/repositories/oauth_repo.py`
- 测试路径: `console/tests/oauth_reauthorization_test.py::OAuthReauthorizationTests`

### 使用前校验 OAuth 服务引用

- Capability ID: `console.oauth.service-validation`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `dao_method`
- 业务入口: `console.repositories.oauth_repo.OAuthRepo.get_oauth_services_by_service_id`
- 代码路径: `console/repositories/oauth_repo.py`
- 测试路径: `console/tests/oauth_repo_validation_test.py::OAuthRepoValidationTestCase.test_get_service_rejects_non_numeric_id_as_not_found`, `console/tests/oauth_repo_validation_test.py::OAuthRepoValidationTestCase.test_update_rejects_deleted_oauth_service_before_reading_home_url`

### 创建带重试 HTTP 适配器的 OAuth 会话

- Capability ID: `console.oauth.session-retry`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.oauth.base.oauth.OAuth2Interface.set_session`
- 代码路径: `console/utils/oauth/base/oauth.py`
- 测试路径: `console/tests/utils/oauth_base_test.py::OAuthBaseTests.test_set_session_builds_retrying_requests_session`

### 列出支持的 OAuth 服务类型

- Capability ID: `console.oauth.supported-types`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.oauth.oauth_types.get_support_oauth_servers`
- 代码路径: `console/utils/oauth/oauth_types.py`
- 测试路径: `console/tests/utils/oauth_types_test.py::OAuthTypeTests.test_get_support_oauth_servers`

### 将刷新的 OAuth access/refresh token 持久化到绑定用户

- Capability ID: `console.oauth.token-update`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.oauth.base.oauth.OAuth2Interface.update_access_token`
- 代码路径: `console/utils/oauth/base/oauth.py`
- 测试路径: `console/tests/utils/oauth_base_test.py::OAuthBaseTests.test_update_access_token_updates_bound_user`

### 拒绝不支持的 OAuth 服务类型

- Capability ID: `console.oauth.unsupported-type`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.oauth.oauth_types.get_oauth_instance`
- 代码路径: `console/utils/oauth/oauth_types.py`
- 测试路径: `console/tests/utils/oauth_types_test.py::OAuthTypeTests.test_get_oauth_instance_unsupported_type`

### 将 OAuth 服务和用户对象绑定到 helper 实例

- Capability ID: `console.oauth.user-binding`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.oauth.base.oauth.OAuth2Interface.set_oauth_user`
- 代码路径: `console/utils/oauth/base/oauth.py`
- 测试路径: `console/tests/utils/oauth_base_test.py::OAuthBaseTests.test_set_oauth_user_and_service`

### Helm Chart GET 参数使用查询序列化器

- Capability ID: `console.openapi.helm-chart-query-schema`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `openapi.views.apps.apps.HelmChart.get`
- 代码路径: `openapi/views/apps/apps.py`
- 测试路径: `console/tests/openapi_swagger_test.py::OpenAPISwaggerMetadataTests.test_helm_chart_get_declares_query_serializer_without_request_body`

### 镜像组件创建使用已授权的路由应用上下文

- Capability ID: `console.openapi.image-component-authorized-app-context`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `openapi.views.apps.apps.ListAppServicesView.post`
- 代码路径: `openapi/views/apps/apps.py`, `console/services/app.py`
- 测试路径: `console/tests/openapi_image_app_context_test.py::OpenAPIImageAppContextTests`

### Region services resolve enterprise team aliases

- Capability ID: `console.openapi.region-service-inspection`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `openapi.views.apps.apps.GetServiceInfoView.get`
- 代码路径: `openapi/views/apps/apps.py`
- 测试路径: `console/tests/quality_gate_regression_test.py::RegionServiceInspectionTests`

### Operator资源读取校验应用存在及团队区域归属

- Capability ID: `console.operator-managed.scoped-application-lookup`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.group_service.GroupService.get_watch_managed_data`
- 代码路径: `console/services/group_service.py`, `console/views/public_areas.py`
- 测试路径: `console/tests/operator_managed_app_scope_test.py::OperatorManagedAppScopeTestCase`

### Skip KubeBlocks services during operator-managed component import

- Capability ID: `console.operator-managed.skip-kubeblocks-services`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.group_service.GroupService.get_watch_managed_data`
- 代码路径: `console/services/group_service.py`
- 测试路径: `console/tests/group_service_test.py::GroupServiceOperatorManagedTests`

### 执行制品包组件自动创建全流程

- Capability ID: `console.package-component.auto-create-flow`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.package_component_service.auto_create_component`
- 代码路径: `console/services/package_component_service.py`
- 测试路径: `console/tests/package_component_service_test.py::PackageComponentServiceTests.test_auto_create_component_runs_full_package_flow`

### 制品包组件检测请求失败时拦截创建

- Capability ID: `console.package-component.check-request-failure`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.package_component_service.auto_create_component`
- 代码路径: `console/services/package_component_service.py`
- 测试路径: `console/tests/package_component_service_test.py::PackageComponentServiceTests.test_auto_create_component_rejects_check_request_failure`

### Expose the current package event in build source metadata

- Capability ID: `console.package-component.current-event-source`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `MCPQueryService.get_component_build_source`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests::test_get_component_build_source_exposes_current_package_event`

### 制品包组件部署失败时拦截创建

- Capability ID: `console.package-component.deploy-failure`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.package_component_service.auto_create_component`
- 代码路径: `console/services/package_component_service.py`
- 测试路径: `console/tests/package_component_service_test.py::PackageComponentServiceTests.test_auto_create_component_rejects_deploy_failure`

### 制品包组件创建时拦截重复英文名

- Capability ID: `console.package-component.duplicate-name-guard`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.package_component_service.auto_create_component`
- 代码路径: `console/services/package_component_service.py`
- 测试路径: `console/tests/package_component_service_test.py::PackageComponentServiceTests.test_auto_create_component_rejects_duplicate_k8s_component_name`

### 单组件流程中拦截多组件制品包检测结果

- Capability ID: `console.package-component.multi-service-guard`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.package_component_service.auto_create_component`
- 代码路径: `console/services/package_component_service.py`
- 测试路径: `console/tests/package_component_service_test.py::PackageComponentServiceTests.test_auto_create_component_rejects_multi_service_package`

### Prevent concurrent package source replacement

- Capability ID: `console.package-component.replace-concurrency-guard`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `PackageComponentService.replace_component`
- 代码路径: `console/services/package_component_service.py`
- 测试路径: `console/tests/package_component_service_test.py::PackageComponentServiceTests::test_replace_component_rejects_stale_expected_event`

### Replace an existing package component in place

- Capability ID: `console.package-component.replace-existing-flow`
- 状态: `active`
- 测试类型: `integration`
- 接口类型: `service_method`
- 业务入口: `PackageComponentService.replace_component`
- 代码路径: `console/services/package_component_service.py`
- 测试路径: `console/tests/package_component_service_test.py::PackageComponentServiceTests::test_replace_component_reuses_service_id_and_triggers_build`

### Return a no-op for an already current package event

- Capability ID: `console.package-component.replace-idempotent`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `PackageComponentService.replace_component`
- 代码路径: `console/services/package_component_service.py`
- 测试路径: `console/tests/package_component_service_test.py::PackageComponentServiceTests::test_replace_component_is_idempotent_for_current_event`

### Reject package replacement for non-package components

- Capability ID: `console.package-component.replace-source-guard`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `service_method`
- 业务入口: `PackageComponentService.replace_component`
- 代码路径: `console/services/package_component_service.py`
- 测试路径: `console/tests/package_component_service_test.py::PackageComponentServiceTests::test_replace_component_rejects_non_package_component`

### Restore package source after synchronous build dispatch failure

- Capability ID: `console.package-component.replace-sync-failure-rollback`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `PackageComponentService.replace_component`
- 代码路径: `console/services/package_component_service.py`
- 测试路径: `console/tests/package_component_service_test.py::PackageComponentServiceTests::test_replace_component_restores_source_when_build_dispatch_fails`

### Expose package replacement through the MCP tool contract

- Capability ID: `console.package-component.replace-tool`
- 状态: `active`
- 测试类型: `integration`
- 接口类型: `service_method`
- 业务入口: `MCPQueryService.replace_component_package`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests::test_replace_component_package_calls_package_service`

### Reject package uploads bound to another component

- Capability ID: `console.package-component.replace-upload-owner-guard`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `service_method`
- 业务入口: `PackageComponentService.replace_component`
- 代码路径: `console/services/package_component_service.py`
- 测试路径: `console/tests/package_component_service_test.py::PackageComponentServiceTests::test_replace_component_rejects_upload_bound_to_another_component`

### 创建制品包组件前必须存在上传记录

- Capability ID: `console.package-component.require-upload-record`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.package_component_service.auto_create_component`
- 代码路径: `console/services/package_component_service.py`
- 测试路径: `console/tests/package_component_service_test.py::PackageComponentServiceTests.test_auto_create_component_requires_existing_upload_record`

### 制品包列表为空时拦截组件创建

- Capability ID: `console.package-component.upload-missing`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.package_component_service.auto_create_component`
- 代码路径: `console/services/package_component_service.py`
- 测试路径: `console/tests/package_component_service_test.py::PackageComponentServiceTests.test_auto_create_component_requires_uploaded_package_list`

### 校验包组件应用 ID

- Capability ID: `console.package-create.group-id-validation`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.app_create.source_code.PackageCreateView.post`
- 代码路径: `console/views/app_create/source_code.py`
- 测试路径: `console/tests/package_create_view_test.py::PackageCreateViewGroupIdTests`

### Package Upload Archive Reuse

- Capability ID: `console.package-upload.archive-reuse`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.package_upload_tool_service`
- 代码路径: `console/services/package_upload_tool_service.py`
- 测试路径: `console/tests/package_upload_tool_service_test.py::PackageUploadToolServiceTests.test_prepare_upload_archive_reuses_supported_package_file`

### Package Upload Archive Zip Dir

- Capability ID: `console.package-upload.archive-zip-dir`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.package_upload_tool_service`
- 代码路径: `console/services/package_upload_tool_service.py`
- 测试路径: `console/tests/package_upload_tool_service_test.py::PackageUploadToolServiceTests.test_prepare_upload_archive_zips_directory`

### Package Upload Delete

- Capability ID: `console.package-upload.delete`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.package-upload.delete]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_delete_package_upload_delegates_to_upload_tool_service`

### Package Upload Delete Flow

- Capability ID: `console.package-upload.delete-flow`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.package_upload_tool_service`
- 代码路径: `console/services/package_upload_tool_service.py`
- 测试路径: `console/tests/package_upload_tool_service_test.py::PackageUploadToolServiceTests.test_delete_upload_cleans_remote_dir_and_marks_record`

### Package Upload File

- Capability ID: `console.package-upload.file`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.package-upload.file]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_upload_package_file_delegates_to_upload_tool_service`

### Package Upload Init

- Capability ID: `console.package-upload.init`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.package-upload.init]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_init_package_upload_delegates_to_upload_tool_service`

### Package Upload Init Flow

- Capability ID: `console.package-upload.init-flow`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.package_upload_tool_service`
- 代码路径: `console/services/package_upload_tool_service.py`
- 测试路径: `console/tests/package_upload_tool_service_test.py::PackageUploadToolServiceTests.test_init_upload_creates_remote_dir_and_record`

### 无上传记录时返回空状态

- Capability ID: `console.package-upload.last-record-empty`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.app_create.source_code.UploadRecordLastView.get`
- 代码路径: `console/views/app_create/source_code.py`
- 测试路径: `console/tests/package_upload_view_test.py::UploadRecordLastViewTests.test_get_keeps_existing_upload_record_response`, `console/tests/package_upload_view_test.py::UploadRecordLastViewTests.test_get_returns_empty_result_without_logging_when_record_is_missing`

### Package Upload Local Package

- Capability ID: `console.package-upload.local-package`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.package-upload.local-package]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_create_component_from_local_package_calls_upload_tool_service`

### Package Upload Local Package Flow

- Capability ID: `console.package-upload.local-package-flow`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.package_upload_tool_service`
- 代码路径: `console/services/package_upload_tool_service.py`
- 测试路径: `console/tests/package_upload_tool_service_test.py::PackageUploadToolServiceTests.test_auto_create_component_from_local_path_runs_full_flow`

### create_component_from_local_package 工具 schema 暴露服务端本地路径指引

- Capability ID: `console.package-upload.local-path-create-schema`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.list_tools[console.package-upload.local-path-create-schema]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_create_component_from_local_package_tool_schema_exposes_server_side_local_path_guidance`

### _normalize_local_path 在路径缺失时抛出结构化详情

- Capability ID: `console.package-upload.local-path-missing-details`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.package_upload_tool_service.PackageUploadToolService._normalize_local_path`
- 代码路径: `console/services/package_upload_tool_service.py`
- 测试路径: `console/tests/package_upload_tool_service_test.py::PackageUploadToolServiceTests.test_normalize_local_path_raises_structured_details_when_path_missing`

### _normalize_local_path 在路径为空时抛出结构化详情

- Capability ID: `console.package-upload.local-path-required-details`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.package_upload_tool_service.PackageUploadToolService._normalize_local_path`
- 代码路径: `console/services/package_upload_tool_service.py`
- 测试路径: `console/tests/package_upload_tool_service_test.py::PackageUploadToolServiceTests.test_normalize_local_path_raises_structured_details_when_path_empty`

### Package Upload Local Path Schema

- Capability ID: `console.package-upload.local-path-schema`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.package-upload.local-path-schema]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_upload_package_file_tool_schema_exposes_local_path_guidance`

### 上传记录不存在时拒绝包组件变更

- Capability ID: `console.package-upload.missing-event-record`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.app_create.source_code.PackageCreateView`
- 代码路径: `console/views/app_create/source_code.py`
- 测试路径: `console/tests/package_upload_view_test.py::PackageCreateViewTests.test_post_returns_404_before_creating_component_when_upload_record_is_missing`, `console/tests/package_upload_view_test.py::PackageCreateViewTests.test_put_returns_404_before_updating_component_when_upload_record_is_missing`

### RainSkills 工具发现隐藏服务端本地软件包工具

- Capability ID: `console.package-upload.rainskills-tool-visibility`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.list_tools[console.package-upload.rainskills-tool-visibility]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_rainskills_hides_server_local_package_tools_only_from_discovery`

### 校验软件包上传记录查询参数

- Capability ID: `console.package-upload.record-required-params`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.app_create.source_code.PackageUploadRecordView.get`
- 代码路径: `console/views/app_create/source_code.py`
- 测试路径: `console/tests/package_upload_view_test.py::PackageUploadRecordViewTests.test_get_rejects_missing_event_id_before_calling_region`

### Package Upload Status

- Capability ID: `console.package-upload.status`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.package-upload.status]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_package_upload_status_delegates_to_upload_tool_service`

### Package Upload Status Flow

- Capability ID: `console.package-upload.status-flow`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.package_upload_tool_service`
- 代码路径: `console/services/package_upload_tool_service.py`
- 测试路径: `console/tests/package_upload_tool_service_test.py::PackageUploadToolServiceTests.test_get_upload_status_reads_packages_and_updates_record`

### Package Upload Upload Flow

- Capability ID: `console.package-upload.upload-flow`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.package_upload_tool_service`
- 代码路径: `console/services/package_upload_tool_service.py`
- 测试路径: `console/tests/package_upload_tool_service_test.py::PackageUploadToolServiceTests.test_upload_package_uploads_archive_and_returns_status`

### 响应以固定数值暴露请求与Region累计耗时且不改变日志及业务返回

- Capability ID: `console.performance.response-timing`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `goodrain_web.performance.PerformanceTimingMiddleware`
- 代码路径: `goodrain_web/performance.py`
- 测试路径: `console/tests/performance_timing_test.py::PerformanceTimingMiddlewareTestCase`

### 多进程幂等同步权限元数据

- Capability ID: `console.permissions.concurrent-initialization`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `dao_method`
- 业务入口: `console.repositories.perm_repo.PermsRepo._sync_permission_settings`
- 代码路径: `console/repositories/perm_repo.py`
- 测试路径: `console/tests/perm_repo_performance_test.py::PermsRepoPerformanceTests.test_changed_permissions_sync_idempotently_within_the_check_interval`

### Historical absolute usage in platform overview metrics

- Capability ID: `console.platform-overview.absolute-metrics`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.platform_overview_service.PlatformOverviewService.get_metrics`
- 代码路径: `console/services/platform_overview_service.py`
- 测试路径: `console/tests/platform_overview_absolute_test.py`

### 平台总览聚合、已启用插件与真实集群版本

- Capability ID: `console.platform-overview.aggregate`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `service_method`
- 业务入口: `console.services.platform_overview_service.PlatformOverviewService`
- 代码路径: `console/services/platform_overview_service.py`, `console/services/platform_plugin_service.py`, `console/services/enterprise_services.py`, `www/apiclient/regionapi.py`
- 测试路径: `console/tests/platform_overview_service_test.py::PlatformOverviewServiceTest`, `console/tests/platform_overview_service_test.py::PlatformPluginInstalledOnlyTest`

### Platform overview HTTP API

- Capability ID: `console.platform-overview.http-api`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.platform_overview`
- 代码路径: `console/views/platform_overview.py`, `console/urls/__init__.py`
- 测试路径: `console/tests/platform_overview_view_test.py::PlatformOverviewViewTest`

### 基于实际监控用量的团队资源排行

- Capability ID: `console.platform-overview.team-usage`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.platform_overview_service.PlatformOverviewService._fetch_team_ranking`
- 代码路径: `console/services/platform_overview_service.py`
- 测试路径: `console/tests/platform_overview_team_usage_test.py::PlatformOverviewTeamUsageTest`

### 配置排行与团队实际用量兼容

- Capability ID: `console.platform-overview.team-usage-compatibility`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.platform_overview_service.PlatformOverviewService._build_team_rankings`
- 代码路径: `console/services/platform_overview_service.py`
- 测试路径: `console/tests/platform_overview_team_usage_compat_test.py::PlatformOverviewTeamUsageCompatibilityTests`

### 批量读取插件最新安装元数据

- Capability ID: `console.platform-plugin.batch-install-metadata`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.platform_plugin_service.PlatformPluginService.list_platform_plugins`
- 代码路径: `console/services/platform_plugin_service.py`, `console/repositories/group.py`
- 测试路径: `console/tests/platform_plugin_read_optimization_test.py::PlatformPluginInstallationBatchTests`

### 安全合并插件目录与架构并发读取

- Capability ID: `console.platform-plugin.coalesced-catalog-reads`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.platform_plugin_service.PlatformPluginService`
- 代码路径: `console/services/platform_plugin_service.py`, `console/utils/coalesced_read_cache.py`
- 测试路径: `console/tests/platform_plugin_read_optimization_test.py::PlatformPluginReadCacheTests`

### 监控插件前后端共用自身 HTTP 服务，不误选 Grafana 或 Redis 依赖

- Capability ID: `console.platform-plugin.monitoring-backend-registration`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.rbd_plugin_sync_service.RBDPluginSyncService.reconcile`
- 代码路径: `console/services/rbd_plugin_sync_service.py`
- 测试路径: `console/tests/rbd_plugin_sync_service_test.py::RBDPluginSyncServiceTests.test_monitoring_plugin_uses_own_api_when_depending_on_grafana_and_redis`, `console/tests/rbd_plugin_sync_service_test.py::RBDPluginSyncServiceTests.test_monitoring_plugin_with_only_redis_dependency_registers_own_api`, `console/tests/rbd_plugin_sync_service_test.py::RBDPluginSyncServiceTests.test_monitoring_backend_uses_selected_frontend_port_instead_of_hardcoded_port`

### 按租户应用和区域限定插件组件与域名读取

- Capability ID: `console.platform-plugin.scoped-component-domain-reads`
- 状态: `active`
- 测试类型: `integration`
- 接口类型: `service_method`
- 业务入口: `console.services.plugin_service.RainbondPluginService.list_plugins`
- 代码路径: `console/repositories/service_group_relation_repo.py`, `console/services/plugin_service.py`
- 测试路径: `console/tests/rbd_plugin_service_test.py::PluginRelationScopeTests`, `console/tests/rbd_plugin_service_test.py::PluginScopedReadIntegrationTests`

### 从前端组件访问地址回填官方虚拟机插件访问前缀

- Capability ID: `console.platform-plugin.vm-access-url-fallback`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.plugin_service.RainbondPluginService.list_plugins`
- 代码路径: `console/services/plugin_service.py`
- 测试路径: `console/tests/rbd_plugin_service_test.py::RainbondPluginServiceTests.test_official_vm_plugin_uses_frontend_component_access_url_when_region_urls_missing`

### 校验虚拟机平台插件运行状态

- Capability ID: `console.platform-plugin.vm-runtime-status-guard`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.platform_plugin_service.PlatformPluginService.ensure_vm_plugin_running`
- 代码路径: `console/services/platform_plugin_service.py`
- 测试路径: `console/tests/platform_plugin_service_test.py::PlatformPluginServiceTests.test_ensure_vm_plugin_running_rejects_non_running_status`

### Infer plugin build architecture from region chaos nodes

- Capability ID: `console.plugin-build.infer-arch`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.plugin_build_arch.resolve_plugin_build_arch`
- 代码路径: `console/services/plugin_build_arch.py`, `console/services/plugin/app_plugin.py`, `console/views/plugin/plugin_manage.py`
- 测试路径: `console/tests/plugin_build_arch_test.py::PluginBuildArchTests`

### 按组件 ID 删除其全部插件关联

- Capability ID: `console.plugin.delete-by-sid`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `dao_method`
- 业务入口: `console.repositories.plugin.service_plugin_repo.AppPluginRelationRepo.delete_by_sid`
- 代码路径: `console/repositories/plugin/service_plugin_repo.py`
- 测试路径: `console/tests/service_plugin_repo_delete_by_sid_test.py::DeleteBySidTest.test_delete_by_sid_deletes_matching_relations`

### 下游端口配置从 ORM 模型对象读取目标组件属性

- Capability ID: `console.plugin.downstream-port-config`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.plugin.app_plugin.AppPluginService.create_plugin_cfg_4marketsvc`
- 代码路径: `console/services/plugin/app_plugin.py`
- 测试路径: `console/tests/app_plugin_downstream_port_test.py::CreatePluginCfg4MarketsvcDownstreamPortTest.test_downstream_port_reads_dest_service_attributes`

### 缺失插件上下文返回404并保留归属检查

- Capability ID: `console.plugin.missing-context-not-found`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.plugin.base.PluginBaseView.initial`
- 代码路径: `console/views/plugin/base.py`
- 测试路径: `console/tests/plugin_missing_context_test.py::PluginMissingContextTests`

### Pod Detail

- Capability ID: `console.pod.detail`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.pod.detail]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_pod_detail_returns_runtime_diagnostics`

### Pod Detail Kubeblocks

- Capability ID: `console.pod.detail-kubeblocks`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[console.pod.detail-kubeblocks]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceApplicationToolTests.test_get_pod_detail_uses_kubeblocks_endpoint_for_kubeblocks_component`

### Treat duplicate region env create as idempotent during inner port enable

- Capability ID: `console.port-inner.env-sync-idempotent`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app_config.env_service.AppEnvVarService.add_service_env_var`
- 代码路径: `console/services/app_config/env_service.py`
- 测试路径: `console/tests/env_service_region_idempotency_test.py::EnvServiceRegionIdempotencyTests.test_add_service_env_var_updates_region_when_env_already_exists`, `console/tests/env_service_region_idempotency_test.py::EnvServiceRegionIdempotencyTests.test_add_service_env_var_retries_add_when_region_update_reports_record_not_found`, `console/tests/env_service_region_idempotency_test.py::EnvServiceRegionIdempotencyTests.test_add_service_env_var_treats_second_add_conflict_as_success`

### Rainskills 审计迁移修复

- Capability ID: `console.rainskills-audit-migration-repair`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `workflow`
- 业务入口: `python manage.py repair_legacy_schema --apps console [--plan]`
- 代码路径: `console/management/commands/repair_legacy_schema.py`, `console/models/main.py`
- 测试路径: `console/tests/legacy_schema_repair_test.py::RepairInitialMigrationTests`

### Rainskills 严格审计启动门禁

- Capability ID: `console.rainskills-audit-strict-startup`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `entrypoint repair plan and strict MCP write audit`
- 代码路径: `entrypoint.sh`, `goodrain_web/settings.py`, `console/management/commands/repair_legacy_schema.py`, `console/services/rainskills_audit_service.py`
- 测试路径: `console/tests/entrypoint_test.py::EntrypointGunicornTest.test_database_startup_plans_repairs_before_applying_and_migrating`, `console/tests/rainskills_audit_service_test.py::RainSkillsAuditServiceSafetyTests.test_confirmation_metadata_is_required_by_default`, `console/tests/mcp_query_rainskills_audit_test.py::MCPQueryRainSkillsAuditTests.test_strict_mode_blocks_legacy_mutation_before_tool_execution`

### 重试 RainSkills 审计终态瞬时数据库锁

- Capability ID: `console.rainskills-audit.transient-terminal-lock-retry`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.rainskills_audit_service.RainSkillsAuditService.finalize_failure`
- 代码路径: `console/services/rainskills_audit_service.py`
- 测试路径: `console/tests/rainskills_audit_service_test.py::RainSkillsAuditServiceSafetyTests.test_terminal_persistence_retries_transient_database_locks`

### Bound deployment report workers without losing deferred reports

- Capability ID: `console.rainskills.deployment-report-backpressure`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `RainSkillsDeploymentService.sweep_once`
- 代码路径: `console/services/rainskills_deployment_service.py`
- 测试路径: `console/tests/rainskills_deployment_service_test.py::RainSkillsDeploymentServiceTests.test_worker_limit_preserves_pending_reports_and_sweeps_fairly`, `console/tests/rainskills_deployment_service_test.py::RainSkillsDeploymentServiceTests.test_report_closes_database_before_network_wait`

### 生成默认随机版本标识

- Capability ID: `console.random.default-version`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.randomutil.make_default_version`
- 代码路径: `console/utils/randomutil.py`
- 测试路径: `console/tests/utils/randomutil_test.py::RandomUtilTests.test_make_default_version`

### WebSocket 连接重置按正常关闭处理

- Capability ID: `console.realtime-proxy.client-reset-close`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `package_function`
- 业务入口: `console.utils.realtime_proxy.proxy_websocket_request`
- 代码路径: `console/utils/realtime_proxy.py`
- 测试路径: `console/tests/realtime_proxy_url_test.py::RealtimeProxyUrlTests.test_websocket_proxy_treats_client_connection_reset_as_normal_close`

### Docker 控制台后端使用 webtty 子协议

- Capability ID: `console.realtime-proxy.docker-console-subprotocol`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `package_function`
- 业务入口: `console.utils.realtime_proxy._backend_websocket_subprotocols`
- 代码路径: `console/utils/realtime_proxy.py`
- 测试路径: `console/tests/realtime_proxy_url_test.py::RealtimeProxyUrlTests.test_docker_console_backend_uses_webtty_subprotocol`

### Docker 控制台活动跟踪在用户输入时刷新

- Capability ID: `console.realtime-proxy.docker-console-user-activity`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `package_function`
- 业务入口: `console.utils.realtime_proxy.DockerConsoleActivityTracker`
- 代码路径: `console/utils/realtime_proxy.py`
- 测试路径: `console/tests/realtime_proxy_url_test.py::RealtimeProxyUrlTests.test_docker_console_activity_tracker_refreshes_on_user_input`

### Docker 控制台活动跟踪忽略 webtty 心跳

- Capability ID: `console.realtime-proxy.docker-console-user-idle-timeout`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `package_function`
- 业务入口: `console.utils.realtime_proxy.DockerConsoleActivityTracker`
- 代码路径: `console/utils/realtime_proxy.py`
- 测试路径: `console/tests/realtime_proxy_url_test.py::RealtimeProxyUrlTests.test_docker_console_activity_tracker_ignores_webtty_ping`

### 文件操作上传原始转发 multipart 请求

- Capability ID: `console.realtime-proxy.file-operate-raw-multipart-forward`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `package_function`
- 业务入口: `console.utils.realtime_proxy.proxy_http_request`
- 代码路径: `console/utils/realtime_proxy.py`
- 测试路径: `console/tests/realtime_proxy_url_test.py::RealtimeProxyUrlTests.test_file_operate_upload_forwards_raw_multipart_body`

### 转发客户端请求的 websocket 子协议

- Capability ID: `console.realtime-proxy.forward-client-subprotocols`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `package_function`
- 业务入口: `console.utils.realtime_proxy._backend_websocket_subprotocols`
- 代码路径: `console/utils/realtime_proxy.py`
- 测试路径: `console/tests/realtime_proxy_url_test.py::RealtimeProxyUrlTests.test_websocket_proxy_keeps_client_requested_subprotocols`

### 实时代理 HTTP 转发

- Capability ID: `console.realtime-proxy.http-forward`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `package_function`
- 业务入口: `console.utils.realtime_proxy.proxy_http_request`
- 代码路径: `console/utils/realtime_proxy.py`
- 测试路径: `console/tests/realtime_proxy_url_test.py::RealtimeProxyUrlTests.test_http_proxy_forwards_upload_request_to_region_websocket_service`

### 实时代理内部目标覆盖

- Capability ID: `console.realtime-proxy.internal-target-override`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `package_function`
- 业务入口: `console.utils.realtime_proxy.build_region_realtime_proxy_url`
- 代码路径: `console/utils/realtime_proxy.py`
- 测试路径: `console/tests/realtime_proxy_url_test.py::RealtimeProxyUrlTests.test_region_proxy_target_prefers_internal_override_for_builtin_region`

### 受控处理客户端中断上传并保留后端故障

- Capability ID: `console.realtime-proxy.interrupted-upload`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `package_function`
- 业务入口: `console.utils.realtime_proxy.proxy_http_request`
- 代码路径: `console/utils/realtime_proxy.py`
- 测试路径: `console/tests/realtime_proxy_url_test.py::RealtimeProxyUrlTests.test_http_proxy_handles_direct_unreadable_post_error`, `console/tests/realtime_proxy_url_test.py::RealtimeProxyUrlTests.test_http_proxy_returns_bad_request_when_client_upload_is_interrupted`, `console/tests/realtime_proxy_url_test.py::RealtimeProxyUrlTests.test_http_proxy_keeps_backend_connection_errors_visible`

### 转发文件夹上传中的重复 multipart 文件字段

- Capability ID: `console.realtime-proxy.multipart-folder-upload-forward`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `package_function`
- 业务入口: `console.utils.realtime_proxy.build_multipart_payload`
- 代码路径: `console/utils/realtime_proxy.py`
- 测试路径: `console/tests/realtime_proxy_url_test.py::RealtimeProxyUrlTests.test_multipart_folder_upload_encodes_repeated_file_field`

### 实时代理流式转发离线应用上传请求

- Capability ID: `console.realtime-proxy.multipart-upload-forward`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `package_function`
- 业务入口: `console.utils.realtime_proxy._should_forward_raw_multipart`
- 代码路径: `console/utils/realtime_proxy.py`
- 测试路径: `console/tests/realtime_proxy_url_test.py::RealtimeProxyUrlTests.test_app_import_upload_forwards_raw_multipart_body`

### 非终端实时代理不触发用户空闲超时

- Capability ID: `console.realtime-proxy.non-terminal-no-user-idle-timeout`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `package_function`
- 业务入口: `console.utils.realtime_proxy.DockerConsoleActivityTracker`
- 代码路径: `console/utils/realtime_proxy.py`
- 测试路径: `console/tests/realtime_proxy_url_test.py::RealtimeProxyUrlTests.test_non_docker_console_activity_tracker_never_user_idle_expires`

### 终端消费确认不延长用户空闲时限

- Capability ID: `console.realtime-proxy.output-ack-idle-timeout`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.realtime_proxy.DockerConsoleActivityTracker.mark_client_message`
- 代码路径: `console/utils/realtime_proxy.py`
- 测试路径: `console/tests/realtime_proxy_url_test.py::RealtimeProxyUrlTests`

### 组件构建包上传原始转发 multipart 请求

- Capability ID: `console.realtime-proxy.package-build-raw-multipart-forward`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `package_function`
- 业务入口: `console.utils.realtime_proxy.proxy_http_request`
- 代码路径: `console/utils/realtime_proxy.py`
- 测试路径: `console/tests/realtime_proxy_url_test.py::RealtimeProxyUrlTests.test_package_build_upload_forwards_raw_multipart_body`

### 实时代理 Region 目标 URL

- Capability ID: `console.realtime-proxy.region-target-url`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `package_function`
- 业务入口: `console.utils.realtime_proxy.build_region_realtime_proxy_url`
- 代码路径: `console/utils/realtime_proxy.py`
- 测试路径: `console/tests/realtime_proxy_url_test.py::RealtimeProxyUrlTests.test_region_proxy_target_keeps_region_websocket_host_for_http`

### 实时代理安全 WebSocket URL

- Capability ID: `console.realtime-proxy.secure-websocket-url`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `package_function`
- 业务入口: `console.utils.realtime_proxy.build_console_realtime_proxy_url`
- 代码路径: `console/utils/realtime_proxy.py`
- 测试路径: `console/tests/realtime_proxy_url_test.py::RealtimeProxyUrlTests.test_console_proxy_url_uses_wss_when_request_is_https`

### 实时代理上传 URL

- Capability ID: `console.realtime-proxy.upload-url`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app_import_and_export_service.get_upload_package_url`
- 代码路径: `console/services/app_import_and_export_service.py`, `console/utils/realtime_proxy.py`
- 测试路径: `console/tests/realtime_proxy_url_test.py::RealtimeProxyUrlTests.test_upload_package_url_returns_console_proxy_path`

### 后端 websocket 使用短读超时检测空闲

- Capability ID: `console.realtime-proxy.websocket-idle-timeout`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `package_function`
- 业务入口: `console.utils.realtime_proxy.open_backend_websocket`
- 代码路径: `console/utils/realtime_proxy.py`
- 测试路径: `console/tests/realtime_proxy_url_test.py::RealtimeProxyUrlTests.test_backend_websocket_uses_short_read_timeout_for_idle_checks`

### 实时代理 WebSocket URL

- Capability ID: `console.realtime-proxy.websocket-url`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app_actions.app_log.AppWebSocketService.get_event_log_ws`
- 代码路径: `console/services/app_actions/app_log.py`, `console/utils/realtime_proxy.py`
- 测试路径: `console/tests/realtime_proxy_url_test.py::RealtimeProxyUrlTests.test_websocket_service_returns_console_proxy_url_without_6060`

### Region Api Batch Create Error Bean

- Capability ID: `console.region-api.batch-create-error-bean`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `www.apiclient.regionapibaseclient.RegionApiBaseHttpClient._check_status`
- 代码路径: `www/apiclient/regionapibaseclient.py`
- 测试路径: `console/tests/regionapibaseclient_test.py::RegionApiBaseHttpClientTestCase.test_check_status_preserves_batch_create_result_bean_for_coded_errors`

### 并发安全创建区域证书目录

- Capability ID: `console.region-api.concurrent-certificate-directory`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `package_function`
- 业务入口: `www.apiclient.regionapibaseclient.create_file`
- 代码路径: `www/apiclient/regionapibaseclient.py`
- 测试路径: `console/tests/regionapibaseclient_test.py::RegionApiBaseHttpClientTestCase.test_create_file_tolerates_concurrent_directory_creation`

### 将上游域名冲突保留为可操作的 409 错误提示

- Capability ID: `console.region-api.domain-conflict-msg`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `www.apiclient.regionapibaseclient.RegionApiBaseHttpClient._check_status`
- 代码路径: `www/apiclient/regionapibaseclient.py`
- 测试路径: `console/tests/regionapibaseclient_test.py::RegionApiBaseHttpClientTestCase.test_check_status_keeps_domain_conflict_as_conflict_error`

### 将 Helm 资源归属冲突转换为可操作错误提示

- Capability ID: `console.region-api.helm-resource-conflict-msg`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `www.apiclient.regionapibaseclient.RegionApiBaseHttpClient._check_status`
- 代码路径: `www/apiclient/regionapibaseclient.py`
- 测试路径: `console/tests/regionapibaseclient_test.py::RegionApiBaseHttpClientTestCase.test_check_status_translates_helm_ownership_conflict_to_actionable_msg_show`

### 跨进程安全发布与复用不可变集群证书版本

- Capability ID: `console.region-api.immutable-certificate-bundle`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `package_function`
- 业务入口: `www.apiclient.certificate_bundle.materialize_certificate_bundle`
- 代码路径: `www/apiclient/certificate_bundle.py`, `www/apiclient/regionapibaseclient.py`
- 测试路径: `console/tests/region_certificate_bundle_test.py::RegionCertificateBundleTestCase`

### 限制轮询请求的 Region 调用时延

- Capability ID: `console.region-api.polling-deadlines`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `www.apiclient.regionapi.RegionInvokeApi polling reads`
- 代码路径: `www/apiclient/regionapi.py`, `console/services/app.py`, `console/services/app_actions/app_log.py`, `console/services/kubeblocks_service.py`, `console/views/app_overview.py`, `console/views/kubeblocks.py`, `console/views/app_event.py`
- 测试路径: `console/tests/regionapi_polling_deadline_test.py::RegionApiPollingDeadlineTests`, `console/tests/regionapi_polling_deadline_test.py::KubeBlocksPollingFlowTests`

### 对非 Helm 冲突保留原始上游错误信息

- Capability ID: `console.region-api.proxy-error-pass-through`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `www.apiclient.regionapibaseclient.RegionApiBaseHttpClient._check_status`
- 代码路径: `www/apiclient/regionapibaseclient.py`
- 测试路径: `console/tests/regionapibaseclient_test.py::RegionApiBaseHttpClientTestCase.test_check_status_keeps_original_message_for_non_helm_conflicts`

### Region API 不可达时返回稳定可重试响应

- Capability ID: `console.region-api.unavailable-response`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `package_function`
- 业务入口: `www.apiclient.regionapibaseclient.RegionApiBaseHttpClient._request`
- 代码路径: `www/apiclient/regionapibaseclient.py`, `console/views/base.py`
- 测试路径: `console/tests/regionapibaseclient_test.py::RegionApiBaseHttpClientTestCase.test_request_translates_retry_exhaustion_to_stable_retryable_503`, `console/tests/regionapibaseclient_test.py::RegionApiBaseHttpClientTestCase.test_request_classifies_timeout_tls_and_other_transport_failures`, `console/tests/regionapibaseclient_test.py::RegionApiBaseHttpClientTestCase.test_retryable_service_unavailable_response_includes_retry_after`

### 统一 Region 上游服务错误

- Capability ID: `console.region-api.upstream-server-error`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `package_function`
- 业务入口: `console.views.base.custom_exception_handler`
- 代码路径: `console/views/base.py`, `goodrain_web/sentry_config.py`
- 测试路径: `console/tests/regionapibaseclient_test.py::RegionApiBaseHttpClientTestCase.test_region_upstream_server_error_returns_retryable_502`, `console/tests/sentry_config_test.py::test_before_send_groups_region_server_errors_by_normalized_upstream_path`

### _check_status 将虚拟机快照功能门禁错误翻译为可操作提示

- Capability ID: `console.region-api.vm-snapshot-feature-gate-msg`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `www.apiclient.regionapibaseclient.RegionApiBaseHttpClient._check_status`
- 代码路径: `www/apiclient/regionapibaseclient.py`
- 测试路径: `console/tests/regionapibaseclient_test.py::RegionApiBaseHttpClientTestCase.test_check_status_translates_snapshot_feature_gate_error_to_actionable_msg_show`

### 查询当前认证企业的数据中心

- Capability ID: `console.region.list-current-enterprise`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.region.QyeryRegionView.get`
- 代码路径: `console/views/region.py`
- 测试路径: `console/tests/region_view_test.py::QueryRegionViewTests.test_get_uses_authenticated_users_enterprise_without_path_parameter`

### 集群部分更新保留未提交字段

- Capability ID: `console.region.partial-update-preserves-required-fields`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `dao_method`
- 业务入口: `console.repositories.region_repo.RegionRepo.update_enterprise_region`
- 代码路径: `console/repositories/region_repo.py`
- 测试路径: `console/tests/region_repo_update_test.py::RegionRepoUpdateTestCase.test_partial_update_preserves_omitted_required_connection_fields`

### 上游协议中断后平静结束 SSE 流

- Capability ID: `console.region.sse-protocol-disconnect`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `www.apiclient.regionapi.RegionInvokeApi.sse_proxy`
- 代码路径: `www/apiclient/regionapi.py`
- 测试路径: `console/tests/regionapi_sse_proxy_test.py::RegionApiSSEProxyTests.test_sse_proxy_ends_cleanly_when_upstream_disconnects`

### SSE proxy disables buffering and forwards idle heartbeats without read-ahead

- Capability ID: `console.region.sse-proxy-buffering`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `RegionInvokeApi.sse_proxy`
- 代码路径: `www/apiclient/regionapi.py`
- 测试路径: `console/tests/regionapi_sse_proxy_test.py::RegionApiSSEProxyTests.test_sse_proxy_disables_proxy_buffering_and_preserves_heartbeats`

### SSE 空闲读取超时后平静结束流

- Capability ID: `console.region.sse-read-timeout`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `www.apiclient.regionapi.RegionInvokeApi.sse_proxy`
- 代码路径: `www/apiclient/regionapi.py`
- 测试路径: `console/tests/regionapi_sse_proxy_test.py::RegionApiSSEProxyTests.test_sse_proxy_ends_cleanly_after_idle_read_timeout`

### SSE 分片安全解码 UTF-8

- Capability ID: `console.region.sse-utf8-streaming`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `www.apiclient.regionapi.RegionInvokeApi.sse_proxy`
- 代码路径: `www/apiclient/regionapi.py`
- 测试路径: `console/tests/regionapi_sse_proxy_test.py::RegionApiSSEProxyTests.test_sse_proxy_decodes_utf8_characters_split_across_chunks`, `console/tests/regionapi_sse_proxy_test.py::RegionApiSSEProxyTests.test_sse_proxy_replaces_invalid_trailing_utf8_without_stopping_stream`

### 依据配置项是否存在选择更新或新增数据中心配置

- Capability ID: `console.region.update-region-config`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.region_services.RegionService.update_region_config`
- 代码路径: `console/services/region_services.py`
- 测试路径: `console/tests/region_config_update_test.py::UpdateRegionConfigTest.test_update_when_config_exists_passes_dict_value`, `console/tests/region_config_update_test.py::UpdateRegionConfigTest.test_add_when_config_missing_passes_json_string_and_desc`

### 兼容阿里云ACR企业版公网和VPC地址及云API查询

- Capability ID: `console.registry.aliyun-enterprise`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.team_services.TeamService.get_cloud_registry_namespaces`
- 代码路径: `console/services/team_services.py`
- 测试路径: `console/tests/registry_service_test.py::AliyunEnterpriseRegistryTestCase`

### Official library image name retains tag

- Capability ID: `console.registry.official-image-name`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.team_services.TeamService.get_full_image_name`
- 代码路径: `console/services/team_services.py`
- 测试路径: `console/tests/quality_gate_regression_test.py::OfficialRegistryImageNameTests`

### 将请求中的布尔参数从字符串或布尔值安全转换

- Capability ID: `console.request-args.bool-coercion`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.reqparse.bool_argument`
- 代码路径: `console/utils/reqparse.py`
- 测试路径: `console/tests/utils/reqparse_test.py::BoolArgumentTestCase`

### 缺失布尔查询参数时返回 false 默认值

- Capability ID: `console.request-args.bool-default-false`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.reqparse.parse_argument`
- 代码路径: `console/utils/reqparse.py`
- 测试路径: `console/tests/utils/reqparse_test.py::ParseArgumentTestCase.test_parse_argument_return_default_false_bool`

### 为布尔查询参数使用 true 默认值

- Capability ID: `console.request-args.bool-default-true`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `workflow`
- 业务入口: `console.utils.reqparse.parse_argument`
- 代码路径: `console/utils/reqparse.py`
- 测试路径: `console/tests/utils/reqparse_test.py::ParseArgumentTestCase.test_parse_argument_return_default_bool`

### 拒绝非法布尔查询参数值

- Capability ID: `console.request-args.bool-invalid`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `workflow`
- 业务入口: `console.utils.reqparse.parse_argument`
- 代码路径: `console/utils/reqparse.py`
- 测试路径: `console/tests/utils/reqparse_test.py::ParseArgumentTestCase.test_parse_argument_return_bool_error`

### 解析布尔查询参数

- Capability ID: `console.request-args.bool-parse`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `workflow`
- 业务入口: `console.utils.reqparse.parse_argument`
- 代码路径: `console/utils/reqparse.py`
- 测试路径: `console/tests/utils/reqparse_test.py::ParseArgumentTestCase.test_parse_argument_return_bool`

### 解析请求 data 载荷并处理默认值与必填校验

- Capability ID: `console.request-args.data-parse`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.reqparse.parse_item`
- 代码路径: `console/utils/reqparse.py`
- 测试路径: `console/tests/utils/reqparse_test.py::ParseDateTestCase`

### 拒绝类型不匹配的默认请求参数

- Capability ID: `console.request-args.default-type-error`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `workflow`
- 业务入口: `console.utils.reqparse.parse_argument`
- 代码路径: `console/utils/reqparse.py`
- 测试路径: `console/tests/utils/reqparse_test.py::ParseArgumentTestCase.test_parse_argument_default_error`

### 整型查询参数缺失时返回空值

- Capability ID: `console.request-args.int-missing`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `workflow`
- 业务入口: `console.utils.reqparse.parse_argument`
- 代码路径: `console/utils/reqparse.py`
- 测试路径: `console/tests/utils/reqparse_test.py::ParseArgumentTestCase.test_not__return_int`

### 解析整型查询参数

- Capability ID: `console.request-args.int-parse`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `workflow`
- 业务入口: `console.utils.reqparse.parse_argument`
- 代码路径: `console/utils/reqparse.py`
- 测试路径: `console/tests/utils/reqparse_test.py::ParseArgumentTestCase.test_parse_argument_return_int`

### 要求提供整型查询参数

- Capability ID: `console.request-args.int-required`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `workflow`
- 业务入口: `console.utils.reqparse.parse_argument`
- 代码路径: `console/utils/reqparse.py`
- 测试路径: `console/tests/utils/reqparse_test.py::ParseArgumentTestCase.test_parse_argument_return_int_must`

### 拒绝缺失的必填整型查询参数

- Capability ID: `console.request-args.int-required-missing`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `workflow`
- 业务入口: `console.utils.reqparse.parse_argument`
- 代码路径: `console/utils/reqparse.py`
- 测试路径: `console/tests/utils/reqparse_test.py::ParseArgumentTestCase.test_not_parse_argument_return_int_must`

### 缺失多值查询参数时返回列表默认值

- Capability ID: `console.request-args.list-default-fallback`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.reqparse.parse_argument`
- 代码路径: `console/utils/reqparse.py`
- 测试路径: `console/tests/utils/reqparse_test.py::ParseArgumentTestCase.test_parse_argument_return_list_default`

### 列表查询参数缺失时返回空值

- Capability ID: `console.request-args.list-missing`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `workflow`
- 业务入口: `console.utils.reqparse.parse_argument`
- 代码路径: `console/utils/reqparse.py`
- 测试路径: `console/tests/utils/reqparse_test.py::ParseArgumentTestCase.test_not_get_argument_return_list`

### 将重复查询参数解析为列表

- Capability ID: `console.request-args.list-parse`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `workflow`
- 业务入口: `console.utils.reqparse.parse_argument`
- 代码路径: `console/utils/reqparse.py`
- 测试路径: `console/tests/utils/reqparse_test.py::ParseArgumentTestCase.test_parse_argument_return_list`

### 要求提供列表查询参数

- Capability ID: `console.request-args.list-required`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `workflow`
- 业务入口: `console.utils.reqparse.parse_argument`
- 代码路径: `console/utils/reqparse.py`
- 测试路径: `console/tests/utils/reqparse_test.py::ParseArgumentTestCase.test_parse_argument_return_list_must`

### 拒绝缺失的必填列表查询参数

- Capability ID: `console.request-args.list-required-missing`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `workflow`
- 业务入口: `console.utils.reqparse.parse_argument`
- 代码路径: `console/utils/reqparse.py`
- 测试路径: `console/tests/utils/reqparse_test.py::ParseArgumentTestCase.test_not_parse_argument_return_list_must`

### 解析查询参数映射时保留 falsy 值

- Capability ID: `console.request-args.parse-args-keep-falsy`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.reqparse.parse_args`
- 代码路径: `console/utils/reqparse.py`
- 测试路径: `console/tests/utils/reqparse_test.py::ParseArgumentTestCase.test_parse_args_keep_falsy_values`

### 按配置批量解析查询参数

- Capability ID: `console.request-args.parse-batch`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `workflow`
- 业务入口: `console.utils.reqparse.parse_args`
- 代码路径: `console/utils/reqparse.py`
- 测试路径: `console/tests/utils/reqparse_test.py::ParseArgumentTestCase.test_parse_args`

### 将查询字符串参数解析为带类型的值

- Capability ID: `console.request-args.query-parse`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.reqparse.parse_argument`
- 代码路径: `console/utils/reqparse.py`
- 测试路径: `console/tests/utils/reqparse_test.py::ParseArgumentTestCase`

### 解析字符串查询参数

- Capability ID: `console.request-args.string-parse`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `workflow`
- 业务入口: `console.utils.reqparse.parse_argument`
- 代码路径: `console/utils/reqparse.py`
- 测试路径: `console/tests/utils/reqparse_test.py::ParseArgumentTestCase.test_parse_argument_return_str`

### 拒绝不支持的请求参数类型

- Capability ID: `console.request-args.type-error`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `workflow`
- 业务入口: `console.utils.reqparse.parse_argument`
- 代码路径: `console/utils/reqparse.py`
- 测试路径: `console/tests/utils/reqparse_test.py::ParseArgumentTestCase.test_value_type_error`

### 从字典请求体中解析字段

- Capability ID: `console.request-data.dict-parse`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `workflow`
- 业务入口: `console.utils.reqparse.parse_item`
- 代码路径: `console/utils/reqparse.py`
- 测试路径: `console/tests/utils/reqparse_test.py::ParseDateTestCase.test_parse_dict_data`

### 解析单个请求体字段

- Capability ID: `console.request-data.item-parse`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `workflow`
- 业务入口: `console.utils.reqparse.parse_item`
- 代码路径: `console/utils/reqparse.py`
- 测试路径: `console/tests/utils/reqparse_test.py::ParseDateTestCase.test_parse_item`

### 要求提供单个请求体字段

- Capability ID: `console.request-data.item-required`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `workflow`
- 业务入口: `console.utils.reqparse.parse_item`
- 代码路径: `console/utils/reqparse.py`
- 测试路径: `console/tests/utils/reqparse_test.py::ParseDateTestCase.test_parse_item_must`

### 拒绝缺失的必填请求体字段

- Capability ID: `console.request-data.item-required-missing`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `workflow`
- 业务入口: `console.utils.reqparse.parse_item`
- 代码路径: `console/utils/reqparse.py`
- 测试路径: `console/tests/utils/reqparse_test.py::ParseDateTestCase.test_not_parse_item_must`

### 批量解析请求体数据

- Capability ID: `console.request-data.parse-batch`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `workflow`
- 业务入口: `console.utils.reqparse.parse_date`
- 代码路径: `console/utils/reqparse.py`
- 测试路径: `console/tests/utils/reqparse_test.py::ParseDateTestCase.test_parse_data`

### 解析请求 data 映射时保留 falsy 值

- Capability ID: `console.request-data.parse-date-keep-falsy`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.reqparse.parse_date`
- 代码路径: `console/utils/reqparse.py`
- 测试路径: `console/tests/utils/reqparse_test.py::ParseDateTestCase.test_parse_date_keep_falsy_values`

### 缺失请求 data 时抛出默认必填字段错误

- Capability ID: `console.request-data.required-default-error`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.reqparse.parse_item`
- 代码路径: `console/utils/reqparse.py`
- 测试路径: `console/tests/utils/reqparse_test.py::ParseDateTestCase.test_parse_item_required_uses_default_error_message`

### 查看资源中心 Pod 日志

- Capability ID: `console.resource-center.pod-logs`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.team_resources.ResourceCenterPodLogsView.get`
- 代码路径: `console/views/team_resources.py`, `www/apiclient/regionapi.py`
- 测试路径: `console/tests/team_resources_test.py::ResourceCenterPodLogsViewTestCase.test_get_sends_heartbeat_before_upstream_logs`, `console/tests/regionapi_sse_proxy_test.py::RegionApiSSEProxyTests.test_sse_proxy_passes_region_auth_headers`, `console/tests/regionapi_sse_proxy_test.py::RegionApiSSEProxyTests.test_sse_proxy_rewrites_console_tenant_name_to_region_tenant_name`, `console/tests/regionapi_sse_proxy_test.py::RegionApiSSEProxyTests.test_get_component_pod_log_uses_bounded_read_timeout`

### 安装与启动时保留清晰的团队 CPU 和内存配额提示

- Capability ID: `console.resource-quota.actionable-errors`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.market_app_service.MarketAppService.install_service`
- 代码路径: `console/exception/main.py`, `console/services/market_app_service.py`, `console/services/market_app/app_upgrade.py`
- 测试路径: `console/tests/market_app_service_test.py::MarketAppQuotaErrorTests`

### Rainbond 安装失败时返回结构化错误且不进入集成中状态

- Capability ID: `console.rke2.cluster-install-structured-helm-error`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.rke2.ClusterRKEInstallRB.post`
- 代码路径: `console/views/rke2.py`, `console/utils/k8s_cli.py`
- 测试路径: `console/tests/rke2_cluster_errors_test.py::ClusterRKEErrorTests.test_cluster_install_returns_structured_helm_error_without_saving_integrating`

### 请求的 RKE 集群元数据缺失时返回 404

- Capability ID: `console.rke2.cluster-missing-metadata-404`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.rke2.ClusterRKE.get`
- 代码路径: `console/views/rke2.py`
- 测试路径: `console/tests/rke2_cluster_errors_test.py::ClusterRKEErrorTests.test_cluster_get_returns_structured_404_when_cluster_metadata_missing`

### 清洗 Rainbond 安装中的 Helm 子进程失败信息

- Capability ID: `console.rke2.helm-subprocess-error-sanitized`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.k8s_cli.K8sClient.install_rainbond`
- 代码路径: `console/utils/k8s_cli.py`
- 测试路径: `console/tests/rke2_cluster_errors_test.py::ClusterRKEErrorTests.test_install_rainbond_returns_sanitized_subprocess_error`

### 保留不支持方法响应

- Capability ID: `console.rke2.preserve-method-not-allowed`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.rke2.BaseClusterView.handle_exception`
- 代码路径: `console/views/rke2.py`
- 测试路径: `console/tests/rke2_cluster_errors_test.py::ClusterRKEErrorTests.test_cluster_install_get_preserves_method_not_allowed`

### Gunicorn 超时覆盖一小时 SSE 长连接

- Capability ID: `console.runtime.sse-gunicorn-timeout`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `entrypoint.sh/Procfile`
- 代码路径: `entrypoint.sh`, `Procfile`
- 测试路径: `console/tests/entrypoint_test.py::EntrypointGunicornTest.test_gunicorn_timeout_outlives_one_hour_sse_streams`

### 镜像构建预压缩静态资源并保持原始响应兼容

- Capability ID: `console.runtime.static-precompression`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `Dockerfile collectstatic and WhiteNoise compression`
- 代码路径: `Dockerfile`
- 测试路径: `console/tests/static_precompression_test.py::StaticPrecompressionTests`

### 保留迁移往返数据并拦截已部分删除的列

- Capability ID: `console.schema.preserve-generated-model-roundtrips`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.legacy_model_roundtrip.repair_generated_model_roundtrips`
- 代码路径: `console/utils/legacy_model_roundtrip.py`, `console/management/commands/repair_legacy_schema.py`
- 测试路径: `console/tests/legacy_model_roundtrip_test.py::LegacyModelRoundtripTests`

### 过滤预期的资源不存在异常

- Capability ID: `console.sentry.expected-not-found-errors`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `package_function`
- 业务入口: `goodrain_web.sentry_config.before_send`
- 代码路径: `goodrain_web/sentry_config.py`
- 测试路径: `console/tests/sentry_config_test.py::test_before_send_drops_expected_not_found_exceptions`, `console/tests/sentry_config_test.py::test_before_send_keeps_server_side_service_and_region_errors`

### 过滤预期的区域操作频繁异常

- Capability ID: `console.sentry.expected-region-frequent-error`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `package_function`
- 业务入口: `goodrain_web.sentry_config.before_send`
- 代码路径: `goodrain_web/sentry_config.py`
- 测试路径: `console/tests/sentry_config_test.py::test_before_send_drops_region_api_frequent_operation_exception`, `console/tests/sentry_config_test.py::test_before_send_keeps_same_exception_name_from_other_modules`

### 发布组件模板时清理 CNB 源码启动命令

- Capability ID: `console.service-share.cnb-publish-command`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.share_services.ShareService.query_share_service_info`
- 代码路径: `console/services/share_services.py`
- 测试路径: `console/tests/service_share_test.py::ShareServiceCNBPublishCommandTestCase`

### 创建组件共享记录

- Capability ID: `console.service-share.create-record`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.service_share.ServiceShareRecordView.post`
- 代码路径: `console/views/service_share.py`, `console/services/share_services.py`
- 测试路径: `console/tests/service_share_test.py::ServiceShareRecordViewTestCase`

### 创建基于快照的服务分享记录

- Capability ID: `console.service-share.create-snapshot-record`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.service_share.ServiceShareRecordView.post`
- 代码路径: `console/views/service_share.py`, `console/services/share_services.py`
- 测试路径: `console/tests/service_share_test.py::ServiceShareRecordViewTestCase.test_post_snapshot_mode_uses_hidden_template_app_id`

### 服务分享异常时返回错误响应

- Capability ID: `console.service-share.error-response`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.service_share.ServiceShareRecordView.post`
- 代码路径: `console/views/service_share.py`
- 测试路径: `console/tests/service_share_test.py::ServiceShareRecordViewTestCase.test_post_returns_500_response_for_unexpected_exception`

### 列出团队本地可分享应用版本

- Capability ID: `console.service-share.local-app-versions`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.share_services.ShareService.get_team_local_apps_versions`
- 代码路径: `console/services/share_services.py`
- 测试路径: `console/tests/service_share_test.py::ShareServicePreferredAppTestCase.test_get_team_local_apps_versions_keeps_team_apps_when_preferred_app_is_hidden_snapshot`

### 解析最近一次分享的应用版本

- Capability ID: `console.service-share.resolve-last-shared-app`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.share_services.ShareService.get_last_shared_app_and_app_list`
- 代码路径: `console/services/share_services.py`
- 测试路径: `console/tests/service_share_test.py::ShareServicePreferredAppTestCase.test_get_last_shared_app_ignores_missing_versions_for_preferred_local_app`

### 允许已停止组件发布

- Capability ID: `console.service-share.stopped-component-publish`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.share_services.ShareService.check_service_source`
- 代码路径: `console/services/share_services.py`
- 测试路径: `console/tests/service_share_test.py::ShareServiceCheckServiceSourceTestCase`

### 查看组件共享详情

- Capability ID: `console.service-share.view-info`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.service_share.ServiceShareInfoView.get`
- 代码路径: `console/views/service_share.py`, `console/services/share_services.py`
- 测试路径: `console/tests/service_share_test.py::ServiceShareInfoViewTestCase`

### 查看分享快照详情

- Capability ID: `console.service-share.view-snapshot-info`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.service_share.ServiceShareInfoView.get`
- 代码路径: `console/views/service_share.py`, `console/services/share_services.py`
- 测试路径: `console/tests/service_share_test.py::ServiceShareInfoViewTestCase.test_get_returns_snapshot_template_payload`

### 将虚拟机系统盘发布为 qcow2 镜像源

- Capability ID: `console.service-share.vm-qcow2-publish`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.share_services.ShareService.sync_event`
- 代码路径: `console/repositories/share_repo.py`, `console/services/share_services.py`
- 测试路径: `console/tests/service_share_test.py::ShareRepoVMServiceSourceTestCase.test_get_service_list_keeps_vm_run_components_for_publish`, `console/tests/service_share_test.py::ShareServiceCreateSnapshotPublishTestCase.test_sync_event_passes_vm_image_source_for_vm_publish`, `console/tests/service_share_test.py::ShareServiceCreateSnapshotPublishTestCase.test_sync_event_passes_vm_export_token_for_live_vm_publish`, `console/tests/service_share_test.py::ShareServiceVMPublishMetadataTestCase`

### 虚拟机发布关机限制

- Capability ID: `console.service-share.vm-shutdown-guard`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.share_services.ShareService.check_service_source`
- 代码路径: `console/services/share_services.py`
- 测试路径: `console/tests/service_share_test.py::ShareServiceCheckServiceSourceTestCase`

### 允许 OAuth 仓库缺少项目 ID

- Capability ID: `console.source-code.optional-oauth-project-id`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app.ConsoleAppService.init_repositories`
- 代码路径: `console/services/app.py`
- 测试路径: `console/tests/app_service_test.py::AppServiceTests.test_init_repositories_defaults_empty_oauth_project_id_to_zero`

### 执行源码组件自动创建全流程

- Capability ID: `console.source-component.auto-create-flow`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.source_component_service.auto_create_component`
- 代码路径: `console/services/source_component_service.py`
- 测试路径: `console/tests/source_component_service_test.py::SourceComponentServiceTests.test_auto_create_component_runs_full_source_flow`

### 应用默认源码构建配置失败时抛错

- Capability ID: `console.source-component.build-config-error`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.source_component_service.apply_default_build_config`
- 代码路径: `console/services/source_component_service.py`
- 测试路径: `console/tests/source_component_service_test.py::SourceComponentServiceTests.test_apply_default_build_config_raises_when_save_fails`

### 源码组件检测失败时中止创建

- Capability ID: `console.source-component.check-failure`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.source_component_service.auto_create_component`
- 代码路径: `console/services/source_component_service.py`
- 测试路径: `console/tests/source_component_service_test.py::SourceComponentServiceTests.test_auto_create_component_raises_on_check_failure`

### 源码组件检测失败时返回首个错误

- Capability ID: `console.source-component.check-poll-failure`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.source_component_service._wait_for_check_result`
- 代码路径: `console/services/source_component_service.py`
- 测试路径: `console/tests/source_component_service_test.py::SourceComponentServiceTests.test_wait_for_check_result_raises_with_first_error_info`

### 源码组件检测轮询直到成功

- Capability ID: `console.source-component.check-poll-success`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.source_component_service._wait_for_check_result`
- 代码路径: `console/services/source_component_service.py`
- 测试路径: `console/tests/source_component_service_test.py::SourceComponentServiceTests.test_wait_for_check_result_retries_until_success`

### 源码组件检测请求失败时拦截创建

- Capability ID: `console.source-component.check-request-failure`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.source_component_service.auto_create_component`
- 代码路径: `console/services/source_component_service.py`
- 测试路径: `console/tests/source_component_service_test.py::SourceComponentServiceTests.test_auto_create_component_rejects_check_request_failure`

### Source Component Check Timeout Pending

- Capability ID: `console.source-component.check-timeout-pending`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.source_component_service`
- 代码路径: `console/services/source_component_service.py`
- 测试路径: `console/tests/source_component_service_test.py::SourceComponentServiceTests.test_auto_create_component_returns_pending_result_when_check_times_out`

### 源码组件部署失败时拦截创建

- Capability ID: `console.source-component.deploy-failure`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.source_component_service.auto_create_component`
- 代码路径: `console/services/source_component_service.py`
- 测试路径: `console/tests/source_component_service_test.py::SourceComponentServiceTests.test_auto_create_component_rejects_deploy_failure`

### 识别源码仓库服务类型

- Capability ID: `console.source-component.detect-server-type`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.source_component_service.infer_server_type`
- 代码路径: `console/services/source_component_service.py`
- 测试路径: `console/tests/source_component_service_test.py::SourceComponentServiceTests.test_infer_server_type_supports_git_svn_and_oss`

### 源码组件创建时拦截重复英文名

- Capability ID: `console.source-component.duplicate-name-guard`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.source_component_service.auto_create_component`
- 代码路径: `console/services/source_component_service.py`
- 测试路径: `console/tests/source_component_service_test.py::SourceComponentServiceTests.test_auto_create_component_rejects_duplicate_k8s_component_name`

### 拦截不支持的源码仓库服务类型

- Capability ID: `console.source-component.invalid-server-type`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.source_component_service.infer_server_type`
- 代码路径: `console/services/source_component_service.py`
- 测试路径: `console/tests/source_component_service_test.py::SourceComponentServiceTests.test_infer_server_type_rejects_unknown_server_type`

### Apply explicit root Dockerfile preference before Maven module branching

- Capability ID: `console.source-component.maven-root-dockerfile-selection`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `SourceComponentService.auto_create_component`
- 代码路径: `console/services/source_component_service.py`, `console/services/mcp_query_service.py`
- 测试路径: `console/tests/source_maven_dockerfile_selection_test.py::MavenRootDockerfileSelectionTests`

### 单组件流程中拦截多组件源码检测结果

- Capability ID: `console.source-component.multi-service-guard`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.source_component_service.auto_create_component`
- 代码路径: `console/services/source_component_service.py`
- 测试路径: `console/tests/source_component_service_test.py::SourceComponentServiceTests.test_auto_create_component_rejects_multi_service_detection`

### 规范化源码来源类型

- Capability ID: `console.source-component.normalize-code-source`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.source_component_service.normalize_code_from`
- 代码路径: `console/services/source_component_service.py`
- 测试路径: `console/tests/source_component_service_test.py::SourceComponentServiceTests.test_normalize_code_from_maps_generic_git_to_gitlab_manual`

### 按来源类型规范化源码版本

- Capability ID: `console.source-component.normalize-code-version`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.source_component_service.normalize_code_version`
- 代码路径: `console/services/source_component_service.py`
- 测试路径: `console/tests/source_component_service_test.py::SourceComponentServiceTests.test_normalize_code_version_handles_tag_and_oss`

### 为 Git 地址追加一次子目录参数

- Capability ID: `console.source-component.normalize-git-url`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.source_component_service.normalize_git_url`
- 代码路径: `console/services/source_component_service.py`
- 测试路径: `console/tests/source_component_service_test.py::SourceComponentServiceTests.test_normalize_git_url_appends_subdirectory_once`

### Source Component Prefer Dockerfile

- Capability ID: `console.source-component.prefer-dockerfile`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.source_component_service`
- 代码路径: `console/services/source_component_service.py`
- 测试路径: `console/tests/source_component_service_test.py::SourceComponentServiceTests.test_auto_create_component_prefers_dockerfile_when_requested`

### Source Component Prefer Dockerfile From Dockerfiles Flag

- Capability ID: `console.source-component.prefer-dockerfile-from-dockerfiles-flag`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.source_component_service`
- 代码路径: `console/services/source_component_service.py`
- 测试路径: `console/tests/source_component_service_test.py::SourceComponentServiceTests.test_auto_create_component_prefers_dockerfile_when_dockerfiles_exist`

### 团队创建申请、审核和额度生效

- Capability ID: `console.team-application.workflow`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.team_applications.TeamApplicationService.review`
- 代码路径: `console/services/team_applications.py`, `console/services/team_application_provisioner.py`, `console/views/team_applications.py`
- 测试路径: `console/tests/team_application_workflow_test.py::TeamApplicationWorkflowTest.test_isolated_lifecycle_and_http_contract`

### 区域架构响应为空时返回空列表

- Capability ID: `console.team-arch.empty-region-response`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.public_areas.TeamArchView.get`
- 代码路径: `console/views/public_areas.py`
- 测试路径: `console/tests/team_overview_query_scope_test.py::TeamOverviewQueryScopeTest.test_team_arch_returns_empty_list_when_region_has_no_architectures`

### 校验域名监控时间范围

- Capability ID: `console.team-domain-monitor.time-range-validation`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.team.TeamSortDomainQueryView.get`
- 代码路径: `console/views/team.py`
- 测试路径: `console/tests/team_sort_domain_query_test.py::TeamSortDomainQueryTimeRangeTests`

### Preserve deleted component metadata in team events

- Capability ID: `console.team-events.deleted-component-metadata`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `package_function`
- 业务入口: `console.views.public_areas._enrich_service_events`
- 代码路径: `console/views/public_areas.py`
- 测试路径: `console/tests/team_overview_query_scope_test.py::TeamOverviewQueryScopeTest.test_team_events_preserve_live_and_deleted_component_targets`

### 仅列出当前用户已加入的团队

- Capability ID: `console.team-query.current-user-membership`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.call_tool[rainbond_query_teams]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceTeamQueryTests.test_query_teams_only_lists_teams_joined_by_current_user`

### 创建团队时拒绝非法命名空间

- Capability ID: `console.team.create-invalid-namespace`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.team.AddTeamView.post`
- 代码路径: `console/views/team.py`
- 测试路径: `console/tests/add_team_namespace_validation_test.py::AddTeamInvalidNamespaceTest.test_invalid_namespace_raises_qualified_name_error_not_typeerror`

### 测试清单校验忽略嵌套 worktree 测试

- Capability ID: `console.test-manifest.ignore-worktrees`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `package_function`
- 业务入口: `scripts.validate_test_manifest.collect_marked_tests`
- 代码路径: `scripts/validate_test_manifest.py`
- 测试路径: `scripts/validate_test_manifest_test.py::ValidateTestManifestTests`

### Unexpected empty marker scans fail closed

- Capability ID: `console.test-manifest.nonempty-marker-control`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `package_function`
- 业务入口: `scripts.validate_test_manifest.validate_manifest`
- 代码路径: `scripts/validate_test_manifest.py`
- 测试路径: `scripts/validate_test_manifest_test.py::ManifestScanCompletenessTests`

### Manifest scan ignores only repository internal excluded directories

- Capability ID: `console.test-manifest.repo-relative-scan`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `package_function`
- 业务入口: `scripts.validate_test_manifest.collect_marked_tests`
- 代码路径: `scripts/validate_test_manifest.py`
- 测试路径: `scripts/validate_test_manifest_test.py::ManifestRootBoundaryTests`

### 测试期间阻止外部 HTTP 请求

- Capability ID: `console.tests.external-http-guard`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `other`
- 业务入口: `conftest._block_external_http_requests`
- 代码路径: `conftest.py`
- 测试路径: `console/tests/external_http_guard_test.py::ExternalHttpGuardTests`

### 返回默认格式的当前日期字符串

- Capability ID: `console.timeutil.current-date-str`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.timeutil.current_time_to_str`
- 代码路径: `console/utils/timeutil.py`
- 测试路径: `console/tests/utils/timeutil_test.py::TimeUtilTests.test_current_time_to_str`

### 返回当前 datetime 对象

- Capability ID: `console.timeutil.current-time`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.timeutil.current_time`
- 代码路径: `console/utils/timeutil.py`
- 测试路径: `console/tests/utils/timeutil_test.py::TimeUtilTests.test_current_time`

### 返回格式化的当前时间字符串

- Capability ID: `console.timeutil.current-time-str`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.timeutil.current_time_str`
- 代码路径: `console/utils/timeutil.py`
- 测试路径: `console/tests/utils/timeutil_test.py::TimeUtilTests.test_current_time_str`

### 将 datetime 对象格式化为指定字符串

- Capability ID: `console.timeutil.format`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.timeutil.time_to_str`
- 代码路径: `console/utils/timeutil.py`
- 测试路径: `console/tests/utils/timeutil_test.py::TimeUtilTests.test_time_to_str`

### 将格式化时间字符串解析为 datetime 对象

- Capability ID: `console.timeutil.parse`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.timeutil.str_to_time`
- 代码路径: `console/utils/timeutil.py`
- 测试路径: `console/tests/utils/timeutil_test.py::TimeUtilTests.test_str_to_time`

### 向企业管理员暴露管理工具集

- Capability ID: `console.tool-visibility.enterprise-admin`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.list_tools[enterprise_admin]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_list_tools_for_enterprise_admin_includes_region_and_enterprise_tools`

### 向普通用户隐藏企业管理工具

- Capability ID: `console.tool-visibility.standard-user`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.list_tools[standard_user]`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_list_tools_for_non_enterprise_admin_hides_region_and_enterprise_tools`

### 拓扑批量状态失败仅记录一次真实异常

- Capability ID: `console.topology.batch-status-error-logging`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.topological_services.TopologicalService.get_group_topological_graph`
- 代码路径: `console/services/topological_services.py`
- 测试路径: `console/tests/app_component_performance_test.py::TopologicalServicePerformanceTests.test_topology_logs_batch_status_failure_once_with_exception_context`

### 拓扑单链轮询及源码一致的实际 iframe 产物

- Capability ID: `console.topology.polling-lifecycle`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `weavescope-topolog.web-api-utils.getNodesDelta`
- 代码路径: `www/static/www/weavescope-topolog-src/app/scripts/utils/topology-polling.js`, `www/static/www/weavescope-topolog-src/app/scripts/utils/web-api-utils.js`, `www/static/www/weavescope-topolog-src/scripts/build-polling-asset.cjs`, `www/static/www/weavescope-topolog/index.html`
- 测试路径: `www/static/www/weavescope-topolog-src/app/scripts/utils/topology-polling.node.test.js`, `www/static/www/weavescope-topolog-src/scripts/polling-asset.node.test.cjs`

### 恢复浏览器进度时核对已完成的升级记录

- Capability ID: `console.upgrade.completed-record-summary`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `GET /console/update/record`
- 代码路径: `console/views/upgrade.py`, `console/services/online_upgrade_record.py`
- 测试路径: `console/tests/sqlite_upgrade_safety_test.py`

### Restrict platform upgrade and status to enterprise administrators and owned regions

- Capability ID: `console.upgrade.enterprise-access`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `UpgradeAdminView.initial; UpgradeView.post/get`
- 代码路径: `console/views/upgrade.py`
- 测试路径: `console/tests/upgrade_result_test.py::UpgradeEnterpriseAccessTests`

### Allow explicit internal version feed when cloud marketplace is disabled

- Capability ID: `console.upgrade.internal-version-feed`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.views.upgrade.fetch_json_data`
- 代码路径: `console/views/upgrade.py`
- 测试路径: `console/tests/upgrade_result_test.py::UpgradeInternalFeedTests`

### Preserve partial region upgrade receipts and forward explicit status targets

- Capability ID: `console.upgrade.region-protocol`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `RegionInvokeApi.upgrade_region/list_upgrade_status`
- 代码路径: `www/apiclient/regionapi.py`
- 测试路径: `console/tests/upgrade_result_test.py::UpgradeRegionProtocolTests`

### Observe every region before planning optional UI omission and submitting online upgrades

- Capability ID: `console.upgrade.region-target-planning`
- 状态: `active`
- 测试类型: `integration`
- 接口类型: `workflow`
- 业务入口: `GET /console/update?planning=true; POST /console/update; regional upgrade status`
- 代码路径: `console/services/online_upgrade_plan.py`, `console/views/upgrade.py`, `www/apiclient/regionapi.py`
- 测试路径: `console/tests/online_upgrade_plan_test.py::OnlineUpgradePlanningTests`

### 跨区域聚合在线升级失败且不误报滚动完成

- Capability ID: `console.upgrade.result-propagation`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `POST /console/update; GET /console/update/regions/<region_name>/status`
- 代码路径: `console/views/upgrade.py`
- 测试路径: `console/tests/upgrade_result_test.py::UpgradeResultTests`

### Restrict failed-region retry scope to evidenced failures and preserve task rollback history

- Capability ID: `console.upgrade.retry-failed-scope-safety`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.online_upgrade_plan.resolve_retry_failed_regions`
- 代码路径: `console/services/online_upgrade_plan.py`, `console/services/online_upgrade_record.py`
- 测试路径: `console/tests/sqlite_upgrade_safety_test.py::RetryFailedScopeSafetyTests::test_classify_live_status_separates_failed_upgrading_completed_and_unknown`, `console/tests/sqlite_upgrade_safety_test.py::RetryFailedScopeSafetyTests::test_resolve_retry_scope_handles_transient_timeout_empty_list_upgrading_and_new_clusters`, `console/tests/sqlite_upgrade_safety_test.py::RetryFailedScopeSafetyTests::test_retry_claim_submission_validates_task_change_and_preserves_rollback_history`

### Prevent UpgradeView failed-region retry from resubmitting completed, upgrading, unknown, or new clusters

- Capability ID: `console.upgrade.retry-failed-view-scope`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `POST /console/update?retry_failed_only=true`
- 代码路径: `console/views/upgrade.py`, `console/services/online_upgrade_plan.py`, `console/services/online_upgrade_record.py`
- 测试路径: `console/tests/online_upgrade_plan_test.py::OnlineUpgradePlanningTests::test_retry_failed_only_view_never_resubmits_completed_upgrading_unknown_or_new_cluster`

### 真实HTTP解码与企业权限链保留升级预检及输入错误

- Capability ID: `console.upgrade.transport-outcomes`
- 状态: `active`
- 测试类型: `integration`
- 接口类型: `workflow`
- 业务入口: `RegionInvokeApi.upgrade_region -> UpgradeView.post/get/dispatch`
- 代码路径: `www/apiclient/regionapi.py`, `console/views/upgrade.py`
- 测试路径: `console/tests/upgrade_transport_test.py::UpgradeTransportOutcomeTests`, `console/tests/upgrade_transport_test.py::UpgradeDispatchAccessTests`

### 校验路径是否满足 URL 路径合法性规则

- Capability ID: `console.url.path-legal`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.urlutil.is_path_legal`
- 代码路径: `console/utils/urlutil.py`
- 测试路径: `console/tests/utils/urlutil_test.py::UrlUtilTests.test_is_path_legal`

### 根据基础路径和参数构建 GET URL

- Capability ID: `console.url.query-build`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.urlutil.set_get_url`
- 代码路径: `console/utils/urlutil.py`
- 测试路径: `console/tests/utils/urlutil_test.py::UrlUtilTests.test_set_get_url`

### 即使没有查询参数也能构建 GET URL

- Capability ID: `console.url.query-empty`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.urlutil.set_get_url`
- 代码路径: `console/utils/urlutil.py`
- 测试路径: `console/tests/utils/urlutil_test.py::UrlUtilTests.test_set_get_url_with_empty_params`

### 批量读取当前用户授权团队区域

- Capability ID: `console.user-details.batch-team-region-reads`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.user_operation.UserDetailsView.get`
- 代码路径: `console/services/region_services.py`, `console/views/user_operation.py`
- 测试路径: `console/tests/user_details_region_batch_test.py::UserDetailsRegionBatchIntegrationTests`, `console/tests/user_details_region_batch_test.py::UserDetailsRegionBatchViewTests`

### 注册缺少用户名时返回表单错误

- Capability ID: `console.user-registration.required-username`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.user_operation.TenantServiceView.post`
- 代码路径: `console/views/user_operation.py`
- 测试路径: `console/tests/user_registration_view_test.py::TenantServiceRegistrationViewTests.test_post_preserves_numeric_username_before_form_validation`, `console/tests/user_registration_view_test.py::TenantServiceRegistrationViewTests.test_post_returns_form_error_when_username_is_missing`

### 生成访问令牌前校验有效期范围

- Capability ID: `console.user.access-key-expiry-bounds`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.user_accesstoken_services.UserAccessTokenServices.create_user_access_key`
- 代码路径: `console/services/user_accesstoken_services.py`
- 测试路径: `console/tests/user_accesstoken_expiry_test.py::UserAccessTokenExpiryTests`

### 删除访问令牌时记录令牌备注

- Capability ID: `console.user.access-token-delete-log`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.user_accesstoken.UserAccessTokenRUDView.delete`
- 代码路径: `console/views/user_accesstoken.py`
- 测试路径: `console/tests/user_accesstoken_delete_log_test.py::UserAccessTokenDeleteLogTest.test_delete_logs_token_note_without_nameerror`

### 查看当前用户身份信息

- Capability ID: `console.user.current-profile`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.mcp_query_service.get_current_user`
- 代码路径: `console/services/mcp_query_service.py`
- 测试路径: `console/tests/mcp_query_service_test.py::MCPQueryServiceToolVisibilityTests.test_get_current_user_returns_identity_and_enterprise_admin_flag`

### 删除收藏视图时记录收藏名称

- Capability ID: `console.user.favorite-delete-log`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.user_operation.UserFavoriteUDView.delete`
- 代码路径: `console/views/user_operation.py`
- 测试路径: `console/tests/user_favorite_delete_log_test.py::UserFavoriteDeleteLogTest`

### 通过用户仓储按用户 ID 列表批量查询用户

- Capability ID: `console.user.get-users-by-ids`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.user_services.UserService.get_users_by_user_ids`
- 代码路径: `console/services/user_services.py`, `console/repositories/user_repo.py`
- 测试路径: `console/tests/user_services_get_by_ids_test.py::GetUsersByUserIdsTest.test_delegates_to_repo_get_by_user_ids`

### Reject invalid password reset links without server errors

- Capability ID: `console.user.password-reset-invalid-link`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `POST /console/users/begin_password_reset`
- 代码路径: `console/views/user_operation.py`
- 测试路径: `console/tests/password_reset_view_test.py::PasswordResetViewTestCase`

### 删除用户时批量交接团队所有权

- Capability ID: `console.users.delete-with-team-transfer`
- 状态: `active`
- 测试类型: `integration`
- 接口类型: `workflow`
- 业务入口: `console.services.user_deletion.UserDeletionService.delete`
- 代码路径: `console/services/user_deletion.py`, `console/services/user_services.py`, `console/views/user.py`, `console/views/user_deletion.py`, `console/urls/__init__.py`
- 测试路径: `console/tests/user_deletion_transfer_test.py::UserDeletionTransferTests`

### Numeric username creation and unambiguous login

- Capability ID: `console.users.numeric-username`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.user_identity`
- 代码路径: `console/services/user_identity.py`, `console/views/user_operation.py`, `console/forms/users_operation.py`, `console/services/user_services.py`, `console/services/user_service.py`, `console/serializer.py`, `console/services/auth/backends.py`, `console/services/login_security_service.py`, `openapi/serializer/user_serializer.py`, `www/services/user.py`, `console/views/team.py`
- 测试路径: `console/tests/numeric_username_test.py::NumericUsernameTests`

### 校验用户展示名称的中英文数字与连接符规则

- Capability ID: `console.validation.display-name`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.validation.validate_name`
- 代码路径: `console/utils/validation.py`
- 测试路径: `console/tests/utils/validation_test.py::NamespaceNormalizationTests.test_validate_name`

### 校验 Kubernetes 合法资源名称格式

- Capability ID: `console.validation.k8s-qualified-name`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.validation.is_qualified_name`
- 代码路径: `console/utils/validation.py`
- 测试路径: `console/tests/utils/validation_test.py::NamespaceNormalizationTests.test_is_qualified_name`

### 比较语义化风格的版本字符串

- Capability ID: `console.version.compare`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.version.compare_version`
- 代码路径: `console/utils/version.py`
- 测试路径: `console/tests/utils/version_test.py::VersionUtilsTests.test_compare_version`

### 筛选出高于当前版本的新版本

- Capability ID: `console.version.newer-filter`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.version.get_new_versions`
- 代码路径: `console/utils/version.py`
- 测试路径: `console/tests/utils/version_test.py::VersionUtilsTests.test_get_new_versions`

### 按降序排列版本字符串

- Capability ID: `console.version.sort-desc`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.utils.version.sorted_versions`
- 代码路径: `console/utils/version.py`
- 测试路径: `console/tests/utils/version_test.py::VersionUtilsTests.test_sorted_versions`

### 虚拟机平台运行状态校验委托到平台插件守卫

- Capability ID: `console.virtual-machine.platform-runtime-guard`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.virtual_machine.VirtualMachineService.ensure_vm_platform_running`
- 代码路径: `console/services/virtual_machine.py`
- 测试路径: `console/tests/vm_create_flow_regression_test.py::VMCreateFlowRegressionTests.test_ensure_vm_platform_running_delegates_to_platform_plugin_guard`

### 使用 registry 导入的系统盘创建虚拟机

- Capability ID: `console.virtual-machine.registry-root-disk`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.virtual_machine.VirtualMachineService.create_vm`
- 代码路径: `console/services/virtual_machine.py`
- 测试路径: `console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests`

### 仅当活跃虚拟机仍引用时阻止删除镜像资产

- Capability ID: `console.vm-asset.delete-active-reference-guard`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.virtual_machine.VirtualMachineService.delete_vm_image`
- 代码路径: `console/services/virtual_machine.py`
- 测试路径: `console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_delete_vm_image_ignores_orphan_vm_asset_attrs`, `console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_delete_vm_image_blocks_active_vm_asset_reference`, `console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_delete_vm_image_ignores_incomplete_vm_service_reference`

### Delete internal VM registry manifest before removing local VM asset

- Capability ID: `console.vm-asset.delete-internal-registry-manifest`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.virtual_machine.VirtualMachineService.delete_vm_image`
- 代码路径: `console/services/virtual_machine.py`, `console/repositories/virtual_machine.py`, `www/apiclient/regionapi.py`
- 测试路径: `console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_delete_vm_image_deletes_unique_internal_registry_manifest`, `console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_delete_vm_image_skips_registry_manifest_when_image_url_is_shared`, `console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_delete_vm_image_skips_registry_manifest_for_external_registry_asset`

### 删除未完成虚拟机组件时保留已就绪镜像资产

- Capability ID: `console.vm-asset.incomplete-service-cleanup-preserves-ready-assets`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.app_actions.app_manage.AppManageService._truncate_service`
- 代码路径: `console/services/app_actions/app_manage.py`
- 测试路径: `console/tests/app_manage_test.py::AppManageIncompleteVMCleanupTests.test_truncate_service_keeps_ready_uploaded_vm_asset`

### 虚拟机镜像资产引用组件列表

- Capability ID: `console.vm-asset.reference-components`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.virtual_machine.VirtualMachineService.serialize_vm_image`
- 代码路径: `console/services/virtual_machine.py`
- 测试路径: `console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_get_vm_asset_includes_explicit_reference_components`, `console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_get_vm_asset_includes_legacy_image_reference_components`

### Route VM batch power through single-component lifecycle APIs

- Capability ID: `console.vm-batch-power.preserve-disks`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app_actions.app_manage.AppManageService.batch_operations`
- 代码路径: `console/services/app_actions/app_manage.py`
- 测试路径: `console/tests/app_manage_test.py::VMBatchPowerSafetyTests`

### VM创建能力响应返回真实持久化存储选项

- Capability ID: `console.vm-capabilities.persistent-storage-options`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.app_config.app_domain.VirtualMachineCapabilityView.get`
- 代码路径: `console/services/app_config/volume_service.py`, `console/views/app_config/app_domain.py`
- 测试路径: `console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_vm_persistent_storage_options_share_service_options_and_filter_unavailable_types`, `console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_vm_storage_options_keep_saas_provider_override`, `console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_vm_persistent_storage_options_accept_dict_and_reject_malformed_region_responses`, `console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_vm_capabilities_include_persistent_storage_options_and_failure_is_not_success`

### VM SSH port uses a string operator when the display name is absent

- Capability ID: `console.vm-create.port-operator`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.app_create.vm_run.VMRunCreateView.post`
- 代码路径: `console/views/app_create/vm_run.py`
- 测试路径: `console/tests/vm_example_password_login_test.py::VMExamplePasswordLoginTests.test_missing_display_name_keeps_ssh_port_operator_a_string`

### Ubuntu VM 示例登录初始化与凭据脱敏

- Capability ID: `console.vm-example.password-login-bootstrap`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.app_create.vm_run.VMRunCreateView.post`
- 代码路径: `console/views/app_create/vm_run.py`, `console/services/virtual_machine.py`, `console/services/vm_login_security.py`, `console/services/k8s_attribute.py`, `console/services/share_services.py`, `console/services/market_app/market_app.py`, `console/services/market_app/new_components.py`, `console/services/market_app/component.py`, `console/services/app_check_service.py`, `console/services/app.py`, `console/views/app_config/app_domain.py`
- 测试路径: `console/tests/vm_example_password_login_test.py::VMExamplePasswordLoginTests`

### 虚拟机来宾状态与配置视图保持真实观测

- Capability ID: `console.vm-guest.profile-observation`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.virtual_machine.VirtualMachineService.get_vm_profile`
- 代码路径: `console/services/vm_guest_status.py`, `console/services/app.py`, `console/services/virtual_machine.py`
- 测试路径: `console/tests/vm_guest_status_test.py::VMGuestStatusNormalizationTests`, `console/tests/vm_profile_runtime_status_test.py::VMGuestStatusIntegrationTests`

### 七类磁盘保留源格式并经专属构建制品交CDI单次导入

- Capability ID: `console.vm-images.single-conversion-import`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `VMRunCreateView -> Builder artifact binding -> build_vm_create_disk_imports`
- 代码路径: `console/services/virtual_machine.py`, `console/views/app_create/vm_run.py`
- 测试路径: `console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_builder_runtime_asset_preserves_plain_disk_source_formats`, `console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_plain_disk_formats_are_inferred_and_single_file_wrappers_rejected`, `console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_single_file_data_disk_requires_owned_publication_and_keeps_source_format`, `console/tests/vm_asset_instantiation_test.py::VMAssetInstantiationTests.test_single_file_disk_assets_cannot_claim_ready_or_disguise_format`, `console/tests/vm_asset_instantiation_test.py::VMAssetInstantiationTests.test_new_disk_asset_metadata_cannot_disguise_validation_as_qcow2`, `console/tests/vm_asset_instantiation_test.py::VMAssetInstantiationTests.test_new_plain_disk_requests_use_owned_build_output_and_keep_legacy_media_paths`, `console/tests/vm_asset_instantiation_test.py::VMAssetInstantiationTests.test_vmdk_url_upload_and_ready_asset_keep_source_metadata_and_registry_runtime`

### 导入已校验发布的VMDK镜像并兼容旧QCOW2制品

- Capability ID: `console.vm-images.vmdk-runtime-root`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `VirtualMachineService.build_vm_create_disk_imports`
- 代码路径: `console/services/virtual_machine.py`
- 测试路径: `console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_vmdk_root_uses_validated_registry_artifact_and_never_installer_layout`, `console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_legacy_converted_vmdk_root_keeps_qcow2_without_new_build`

### Normalize VMDK source metadata across asset ingestion and URL paths

- Capability ID: `console.vm-images.vmdk-source-format`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `VirtualMachineService.normalize_vm_source_format`
- 代码路径: `console/services/virtual_machine.py`
- 测试路径: `console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_vmdk_source_inference_uses_url_path_and_preserves_compression`, `console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_vmdk_asset_metadata_is_normalized_and_unknown_format_rejected`

### Persist VM task request and reconcile Region evidence across restart

- Capability ID: `console.vm-jobs.durable-observation`
- 状态: `active`
- 测试类型: `integration`
- 接口类型: `workflow`
- 业务入口: `console.services.vm_restore_worker.VMJobRunner`
- 代码路径: `console/services/vm_restore_worker.py`, `console/services/vm_restore_journal.py`, `console/management/commands/run_vm_restore_jobs.py`
- 测试路径: `console/tests/vm_job_runtime_test.py`, `console/tests/vm_job_process_restart_test.py`

### Report scoped durable task status and unavailable write capabilities

- Capability ID: `console.vm-jobs.scoped-status`
- 状态: `active`
- 测试类型: `integration`
- 接口类型: `view_endpoint`
- 业务入口: `GET /console/teams/{team}/apps/{alias}/vm-jobs/{operation}`
- 代码路径: `console/views/vm_jobs.py`, `console/services/vm_snapshot_admission.py`
- 测试路径: `console/tests/vm_job_views_test.py`

### 仅安装虚拟机插件后启动任务并隔离任务故障

- Capability ID: `console.vm-jobs.supervised-runtime`
- 状态: `active`
- 测试类型: `integration`
- 接口类型: `workflow`
- 业务入口: `console.vm_job_supervisor.supervise`
- 代码路径: `console/vm_job_supervisor.py`, `console/services/vm_job_health.py`, `console/services/vm_job_activation.py`, `console/services/vm_restore_worker.py`, `entrypoint.sh`
- 测试路径: `console/tests/vm_job_supervisor_test.py`, `console/tests/vm_job_health_test.py`, `console/tests/vm_job_activation_test.py`

### 在缺少查询参数时从插件回填虚拟机概览 VNC 地址

- Capability ID: `console.vm-overview.vnc-url-plugin-fallback`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.app_overview.AppDetailView.get`
- 代码路径: `console/views/app_overview.py`
- 测试路径: `console/tests/vm_detail_view_test.py::AppVMDetailViewTests.test_get_builds_vm_vnc_url_from_plugin_fallback_when_query_param_missing`

### VM profile falls back to template root disk metadata

- Capability ID: `console.vm-profile.template-root-disk-fallback`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.virtual_machine.VirtualMachineService.get_vm_profile`
- 代码路径: `console/services/virtual_machine.py`
- 测试路径: `console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_get_vm_profile_falls_back_to_template_root_disk_metadata_when_asset_missing`

### VM restore private attribute transfer boundary

- Capability ID: `console.vm-restore.attribute-transfer`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.vm_login_security.filter_vm_login_transfer_attributes`
- 代码路径: `console/services/vm_login_security.py`, `console/services/backup_service.py`, `console/services/market_app/original_app.py`, `console/services/market_app/app_restore.py`, `console/services/app_version_service.py`, `console/services/app.py`, `console/services/app_check_service.py`, `console/services/app_import_and_export_service.py`
- 测试路径: `console/tests/vm_restore_attribute_transfer_test.py::VMRestoreAttributeTransferTestCase`, `console/tests/vm_restore_attribute_transfer_test.py::VMRestoreStoredTemplateTransferTestCase`, `console/tests/vm_restore_attribute_transfer_test.py::VMRestorePublicVersionComparisonTestCase`

### 恢复命令持久意图与观察

- Capability ID: `console.vm-restore.command-journal`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.vm_restore_journal.VMRestoreJournal.issue_restore_command`
- 代码路径: `console/services/vm_restore_journal.py`
- 测试路径: `console/tests/vm_restore_command_journal_test.py::VMRestoreCommandJournalTests`

### 恢复命令硬退出与进程续作

- Capability ID: `console.vm-restore.command-process-restart`
- 状态: `active`
- 测试类型: `integration`
- 接口类型: `workflow`
- 业务入口: `console.services.vm_restore_worker.VMJobRunner.process`
- 代码路径: `console/services/vm_restore_command_worker.py`, `console/services/vm_restore_journal.py`, `console/services/vm_restore_worker.py`
- 测试路径: `console/tests/vm_restore_command_process_restart_test.py::VMRestoreCommandProcessRestartTests`

### 恢复 Worker 真实 SDK 命令对账

- Capability ID: `console.vm-restore.command-worker`
- 状态: `active`
- 测试类型: `integration`
- 接口类型: `workflow`
- 业务入口: `console.services.vm_restore_command_worker.RestoreCommandRunner.process`
- 代码路径: `console/services/vm_restore_command_worker.py`, `console/services/vm_restore_worker.py`
- 测试路径: `console/tests/vm_restore_command_worker_test.py::VMRestoreCommandWorkerTests`

### 固定 Go v1.1 配置哈希与电源封存

- Capability ID: `console.vm-restore.config-seals-v11`
- 状态: `active`
- 测试类型: `integration`
- 接口类型: `service_method`
- 业务入口: `console.services.vm_restore_journal.restore_observation`
- 代码路径: `console/services/vm_restore_journal.py`, `console/utils/vm_restore_config.py`
- 测试路径: `console/tests/vm_restore_config_v11_test.py::VMRestoreConfigV11Tests`

### Internal durable VM restore journal

- Capability ID: `console.vm-restore.journal`
- 状态: `active`
- 测试类型: `integration`
- 接口类型: `service_method`
- 业务入口: `console.services.vm_restore_journal.VMRestoreJournal`
- 代码路径: `console/services/vm_restore_journal.py`
- 测试路径: `console/tests/vm_restore_journal_test.py::VMRestoreJournalTestCase`

### 原请求不可变与本地源绑定单调日志

- Capability ID: `console.vm-restore.journal-integrity`
- 状态: `active`
- 测试类型: `integration`
- 接口类型: `workflow`
- 业务入口: `console.services.vm_restore_journal.VMRestoreJournal.record_restore_status`
- 代码路径: `console/services/vm_restore_journal.py`, `console/services/vm_restore_command_worker.py`
- 测试路径: `console/tests/vm_journal_integrity_repair_test.py::VMJournalIntegrityRepairTests`

### Proxy scoped native VM snapshot restores

- Capability ID: `console.vm-restore.native-http`
- 状态: `active`
- 测试类型: `integration`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.vm_snapshot.VMSnapshotRestoreView`
- 代码路径: `console/views/vm_snapshot.py`, `console/services/vm_snapshot_restore.py`, `www/apiclient/regionapi.py`, `console/urls/__init__.py`
- 测试路径: `console/tests/vm_snapshot_read_api_test.py::VMSnapshotReadAPITestCase.test_native_restore_start_and_status_keep_scoped_region_contract`, `console/tests/vm_snapshot_read_api_test.py::VMSnapshotReadAPITestCase.test_native_restore_rejects_unscoped_or_invalid_requests_before_region`, `console/tests/vm_snapshot_read_api_test.py::VMSnapshotReadAPITestCase.test_native_restore_advance_contract_is_optional_strict_and_readonly`, `console/tests/vm_snapshot_read_api_test.py::VMSnapshotReadAPITestCase.test_native_restore_configuration_changed_is_safe_nonretryable_and_bilingual`

### 读取续作前验证持久 pending 请求下界

- Capability ID: `console.vm-restore.pending-read-floor`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.vm_restore_journal.restore_rpc_state`
- 代码路径: `console/services/vm_restore_journal.py`
- 测试路径: `console/tests/vm_journal_pending_floor_test.py::PendingReadFloorTests`

### VM restore private attribute public boundary

- Capability ID: `console.vm-restore.private-attributes`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.k8s_attribute.ComponentK8sAttributeService`
- 代码路径: `console/utils/vm_restore_attributes.py`, `console/repositories/k8s_attribute.py`, `console/services/k8s_attribute.py`
- 测试路径: `console/tests/vm_restore_private_attributes_test.py::VMRestorePrivateAttributesTestCase`

### 虚拟机恢复作用域有界RPC

- Capability ID: `console.vm-restore.region-rpc-v1`
- 状态: `active`
- 测试类型: `integration`
- 接口类型: `service_method`
- 业务入口: `www.apiclient.regionapi.RegionInvokeApi.command_vm_restore`
- 代码路径: `www/apiclient/regionapi.py`, `console/utils/vm_restore_rpc.py`
- 测试路径: `console/tests/vm_restore_rpc_test.py::VMRestoreRPCSDKTests`

### update_check_app 为新建虚拟机根盘使用所选存储类型

- Capability ID: `console.vm-root-disk-selected-storage-type`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app.AppService.update_check_app`
- 代码路径: `console/services/app.py`
- 测试路径: `console/tests/vm_live_migration_storage_test.py::VMLiveMigrationStorageTests.test_update_check_app_uses_selected_storage_type_for_new_vm_root_disk`

### 校验新建虚拟机镜像资产名称

- Capability ID: `console.vm-run.new-asset-image-name-validation`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.app_create.vm_run.VMRunCreateView.post`
- 代码路径: `console/services/vm_boot_source.py`, `console/views/app_create/vm_run.py`
- 测试路径: `console/tests/vm_asset_instantiation_test.py::VMAssetInstantiationTests.test_vm_run_rejects_invalid_image_name_before_new_asset_or_component_creation`, `console/tests/vm_asset_instantiation_test.py::VMAssetInstantiationTests.test_vm_run_rejects_non_string_image_name_and_import_sources`, `console/tests/vm_asset_instantiation_test.py::VMAssetInstantiationTests.test_vm_runtime_image_name_validator_enforces_oci_tag_boundaries`

### New plain disk requests consume owned Builder runtime outputs

- Capability ID: `console.vm-run.plain-builder-runtime`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `POST /console/teams/{tenant}/apps/vm_run`
- 代码路径: `console/views/app_create/vm_run.py`, `console/services/virtual_machine.py`
- 测试路径: `console/tests/vm_asset_instantiation_test.py::VMAssetInstantiationTests.test_new_plain_disk_requests_use_owned_build_output_and_keep_legacy_media_paths`

### 虚拟机平台异常时禁止创建虚拟机组件

- Capability ID: `console.vm-run.platform-runtime-guard`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.app_create.vm_run.VMRunCreateView.post`
- 代码路径: `console/views/app_create/vm_run.py`
- 测试路径: `console/tests/vm_asset_instantiation_test.py::VMAssetInstantiationTests.test_vm_run_create_rejects_when_vm_plugin_not_running`

### 创建虚拟机前拒绝 root SSH 初始化

- Capability ID: `console.vm-run.reject-root-ssh-bootstrap`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `POST /console/teams/{team}/apps/vm_run`
- 代码路径: `console/services/virtual_machine.py`, `console/views/app_create/vm_run.py`
- 测试路径: `console/tests/vm_asset_instantiation_test.py::VMAssetInstantiationTests.test_vm_ssh_bootstrap_rejects_root_with_non_root_username_hint`, `console/tests/vm_asset_instantiation_test.py::VMAssetInstantiationTests.test_vm_run_rejects_root_ssh_before_any_creation`

### Reject ambiguous and unsafe VM URL and upload sources before side effects

- Capability ID: `console.vm-run.source-input-boundary`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `POST /console/teams/{tenant}/apps/vm_run`
- 代码路径: `console/views/app_create/vm_run.py`, `console/services/virtual_machine.py`
- 测试路径: `console/tests/vm_asset_instantiation_test.py::VMAssetInstantiationTests.test_vm_run_sources_are_unambiguous_and_scoped_before_side_effects`, `console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_vmdk_asset_metadata_is_normalized_and_unknown_format_rejected`

### 校验 Linux 虚拟机 SSH 初始化并登记内网端口

- Capability ID: `console.vm-run.ssh-public-key-bootstrap`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.app_create.vm_run.VMRunCreateView.post`
- 代码路径: `console/views/app_create/vm_run.py`, `console/services/virtual_machine.py`
- 测试路径: `console/tests/vm_asset_instantiation_test.py::VMAssetInstantiationTests.test_vm_ssh_bootstrap_accepts_only_linux_disk_images`, `console/tests/vm_asset_instantiation_test.py::VMAssetInstantiationTests.test_vm_run_rejects_invalid_ssh_before_creating_asset_or_component`, `console/tests/vm_asset_instantiation_test.py::VMAssetInstantiationTests.test_vm_run_records_linux_ssh_runtime_and_internal_port_before_returning`, `console/tests/vm_asset_instantiation_test.py::VMAssetInstantiationTests.test_vm_run_rolls_back_asset_component_attrs_group_and_port_when_ssh_port_fails`, `console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_build_vm_runtime_attrs_maps_ssh_inputs_and_preserves_uefi_firmware_mode`, `console/tests/virtual_machine_service_test.py::VirtualMachineServiceTests.test_create_region_service_includes_ssh_attrs_and_internal_port_without_exposing_key_in_profile`

### Create VMDK VM sources with explicit format and bootstrap trust boundaries

- Capability ID: `console.vm-run.vmdk-source`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `POST /console/teams/{tenant}/apps/vm_run`
- 代码路径: `console/views/app_create/vm_run.py`, `console/services/virtual_machine.py`
- 测试路径: `console/tests/vm_asset_instantiation_test.py::VMAssetInstantiationTests.test_vmdk_url_upload_and_ready_asset_keep_source_metadata_and_registry_runtime`, `console/tests/vm_asset_instantiation_test.py::VMAssetInstantiationTests.test_vm_run_explicit_source_format_rejects_unknown_before_side_effects`, `console/tests/vm_asset_instantiation_test.py::VMAssetInstantiationTests.test_vmdk_source_does_not_gain_ssh_or_noble_password_bootstrap_trust`

### Compare logical Region capacity without rewriting physical snapshot bytes

- Capability ID: `console.vm-snapshot.capacity-evidence`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `SnapshotJobRunner -> SnapshotCapacityEvidence -> SnapshotManifestService`
- 代码路径: `console/services/vm_snapshot_job_worker.py`, `console/services/vm_snapshot_manifest_ack.py`
- 测试路径: `console/tests/vm_snapshot_capacity_test.py::SnapshotCapacityTests`, `console/tests/vm_snapshot_jobs_worker_test.py::SnapshotJobsWorkerTests`

### 普通快照持久任务入队与唯一后台执行闭环

- Capability ID: `console.vm-snapshot.durable-worker`
- 状态: `active`
- 测试类型: `integration`
- 接口类型: `workflow`
- 业务入口: `console.services.vm_snapshot_jobs.SnapshotJobService.submit -> VMJobRunner default snapshot factory`
- 代码路径: `console/services/vm_snapshot_jobs.py`, `console/services/vm_snapshot_authority.py`, `console/services/vm_snapshot_job_worker.py`, `console/services/vm_restore_journal.py`, `console/services/vm_restore_worker.py`, `console/views/vm_jobs.py`
- 测试路径: `console/tests/vm_snapshot_jobs_worker_test.py`

### Scoped durable snapshot HTTP enqueue and canonical status

- Capability ID: `console.vm-snapshot.enqueue-api`
- 状态: `active`
- 测试类型: `integration`
- 接口类型: `view_endpoint`
- 业务入口: `POST /console/teams/{team}/apps/{alias}/vm-snapshots -> SQL job; GET /vm-jobs/{operation_id}`
- 代码路径: `console/services/vm_snapshot_create.py`, `console/views/vm_snapshot.py`, `console/urls/__init__.py`
- 测试路径: `console/tests/vm_snapshot_enqueue_api_test.py`

### 当前虚拟机完整盘集合快照能力读取

- Capability ID: `console.vm-snapshot.existing-capability`
- 状态: `active`
- 测试类型: `integration`
- 接口类型: `view_endpoint`
- 业务入口: `GET /console/teams/{team}/apps/{alias}/vm-snapshot-capability`
- 代码路径: `console/services/vm_existing_snapshot_capability.py`, `console/services/vm_snapshot_read.py`, `console/views/vm_snapshot.py`, `www/apiclient/regionapi.py`, `console/urls/__init__.py`
- 测试路径: `console/tests/vm_existing_snapshot_capability_test.py::ExistingVMSnapshotCapabilityTests`

### Discover active snapshot jobs and explicitly retry the original immutable request

- Capability ID: `console.vm-snapshot.explicit-retry`
- 状态: `active`
- 测试类型: `integration`
- 接口类型: `workflow`
- 业务入口: `GET /vm-jobs/active; POST /vm-jobs/{operation_id}/retry`
- 代码路径: `console/services/vm_snapshot_jobs.py`, `console/services/vm_restore_journal.py`, `console/views/vm_jobs.py`, `console/urls/__init__.py`
- 测试路径: `console/tests/vm_snapshot_enqueue_api_test.py::SnapshotEnqueueAPITests`, `console/tests/vm_snapshot_jobs_worker_test.py::SnapshotJobsWorkerTests`

### 普通虚拟机快照manifest提交后ACK构造与证据拒绝

- Capability ID: `console.vm-snapshot.manifest-ack-helper`
- 状态: `active`
- 测试类型: `integration`
- 接口类型: `workflow`
- 业务入口: `console.services.vm_snapshot_manifest_ack.SnapshotManifestService`
- 代码路径: `console/services/vm_snapshot_manifest_ack.py`
- 测试路径: `console/tests/vm_snapshot_manifest_ack_test.py`

### Private VM journal public boundary and original exposure controls

- Capability ID: `console.vm-snapshot.private-control-boundary`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `public attribute service/repository and isolated SQL internal journal`
- 代码路径: `console/services/k8s_attribute.py`, `console/repositories/k8s_attribute.py`, `console/utils/vm_restore_attributes.py`
- 测试路径: `console/tests/vm_snapshot_private_boundary_test.py`

### 在实际Main源码上按组件权限读取快照

- Capability ID: `console.vm-snapshot.read-api`
- 状态: `active`
- 测试类型: `integration`
- 接口类型: `view_endpoint`
- 业务入口: `GET /console/teams/{tenantName}/apps/{serviceAlias}/vm-snapshots[/{snapshot_name}]`
- 代码路径: `console/services/vm_snapshot_read.py`, `console/views/vm_snapshot.py`, `console/urls/__init__.py`, `console/utils/perms_route_config.py`, `www/apiclient/regionapi.py`
- 测试路径: `console/tests/vm_snapshot_read_api_test.py::VMSnapshotReadAPITestCase`

### 虚拟机快照 Region 调用与受理状态契约

- Capability ID: `console.vm-snapshot.region-client`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `www.apiclient.regionapi.RegionInvokeApi.prepare_vm_snapshot`
- 代码路径: `www/apiclient/regionapi.py`
- 测试路径: `console/tests/vm_snapshot_region_client_test.py::VMSnapshotRegionClientTestCase`

### 传输前拒绝非法虚拟机快照路径

- Capability ID: `console.vm-snapshot.region-client-path-validation`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `RegionInvokeApi snapshot request path validation`
- 代码路径: `www/apiclient/regionapi.py`
- 测试路径: `console/tests/vm_snapshot_region_client_path_test.py::VMSnapshotRegionClientPathTestCase`

### Bounded snapshot SDK raw status and private transport

- Capability ID: `console.vm-snapshot.sdk-hooks`
- 状态: `active`
- 测试类型: `integration`
- 接口类型: `service_method`
- 业务入口: `RegionInvokeApi snapshot methods`
- 代码路径: `www/apiclient/regionapi.py`
- 测试路径: `console/tests/vm_snapshot_create_api_test.py`

### 正确识别原始及压缩虚拟机镜像格式

- Capability ID: `console.vm-source.raw-format-inference`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `VirtualMachineService._infer_asset_format`
- 代码路径: `console/services/virtual_machine.py`
- 测试路径: `console/tests/virtual_machine_service_test.py::VMImageFormatInferenceTests`

### 允许虚拟机使用任意访问模式的存储

- Capability ID: `console.vm-storage-any-access-mode`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app_config.volume_service.AppVolumeService.build_vm_live_migration_volume_settings`
- 代码路径: `console/services/app_config/volume_service.py`
- 测试路径: `console/tests/vm_live_migration_storage_test.py::VMLiveMigrationStorageTests`

### Strict managed snapshot storage eligibility projection

- Capability ID: `console.vm-storage.managed-snapshot-projection`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `AppVolumeService.get_vm_persistent_storage_options -> project_creation_storage_option`
- 代码路径: `console/services/vm_storage_snapshot.py`, `console/services/app_config/volume_service.py`
- 测试路径: `console/tests/vm_managed_storage_projection_test.py`

### 虚拟机存储快照能力透传

- Capability ID: `console.vm-storage.snapshot-capability`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app_config.volume_service.AppVolumeService.get_vm_persistent_storage_options`
- 代码路径: `console/services/vm_storage_snapshot.py`, `console/services/app_config/volume_service.py`
- 测试路径: `console/tests/vm_storage_snapshot_capability_test.py::VMStorageSnapshotCapabilityTestCase`

### delete 允许异常状态虚拟机跳过运行中校验

- Capability ID: `console.vm-template-import.delete-abnormal-vm`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.app_actions.app_manage.AppManageService.delete`
- 代码路径: `console/services/app_actions/app_manage.py`
- 测试路径: `console/tests/app_manage_test.py::AppManageVMRestoreDeleteTests.test_delete_allows_abnormal_vm_to_skip_running_guard`

### Allow deleting restoring VM components

- Capability ID: `console.vm-template-import.delete-restoring-vm`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app_actions.app_manage.AppManageService.delete`
- 代码路径: `console/services/app_actions/app_manage.py`
- 测试路径: `console/tests/app_manage_test.py::AppManageVMRestoreDeleteTests`

### VM template import restore operation record exposes progress

- Capability ID: `console.vm-template-import.restore-operation-record`
- 状态: `active`
- 测试类型: `unit`
- 接口类型: `service_method`
- 业务入口: `console.services.app_actions.app_log.AppEventService.build_vm_restore_event`
- 代码路径: `console/services/app_actions/app_log.py`, `console/services/app.py`, `console/views/app_event.py`
- 测试路径: `console/tests/vm_profile_runtime_status_test.py::VMRestoreEventTests.test_build_vm_restore_event_exposes_progress_and_importer_logs`, `console/tests/vm_profile_runtime_status_test.py::VMRestoreEventTests.test_build_vm_restore_event_marks_success_after_import_finishes`

### 旧快照再公开发布时剥离虚拟机初始化凭据

- Capability ID: `console.vm-template.legacy-republish-initialization-isolation`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `ShareService._build_publish_template_from_snapshot`
- 代码路径: `console/services/share_services.py`, `console/services/vm_login_security.py`
- 测试路径: `console/tests/vm_example_password_login_test.py::VMExamplePasswordLoginTests.test_legacy_snapshot_republish_strips_initialization_without_mutating_private_source`

### 公开模板剥离初始化凭据并保留私有恢复

- Capability ID: `console.vm-template.login-initialization-isolation`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `Public template export/import versus private VM restore and Region sync`
- 代码路径: `console/services/vm_login_security.py`, `console/services/share_services.py`, `console/services/market_app/market_app.py`, `console/services/market_app/app_restore.py`, `console/services/backup_service.py`
- 测试路径: `console/tests/vm_example_password_login_test.py::VMExamplePasswordLoginTests.test_public_share_and_legacy_template_import_remove_all_login_initialization`, `console/tests/vm_example_password_login_test.py::VMExamplePasswordLoginTests.test_internal_region_sync_preserves_owned_password_initialization`, `console/tests/vm_example_password_login_test.py::VMExamplePasswordLoginTests.test_template_upgrade_ignores_old_ssh_pair_without_replacing_owner_pair`, `console/tests/vm_example_password_login_test.py::VMExamplePasswordLoginTests.test_transfer_helper_drops_partial_pairs_and_empty_legacy_fields_without_mutation`, `console/tests/vm_example_password_login_test.py::VMExamplePasswordLoginTests.test_owner_generic_api_still_reads_ssh_username_and_public_key`, `console/tests/vm_example_password_login_test.py::VMExamplePasswordLoginTests.test_private_group_backup_keeps_hash_for_vm_restore`

### 同虚拟机私有快照回退保留 SSH 初始化

- Capability ID: `console.vm-template.private-rollback-initialization`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `Private snapshot reconstruction and failed-upgrade Region rollback`
- 代码路径: `console/services/market_app/app_restore.py`, `console/services/market_app/market_app.py`, `console/services/backup_service.py`
- 测试路径: `console/tests/vm_example_password_login_test.py::VMExamplePasswordLoginTests.test_private_snapshot_and_failed_upgrade_rollback_keep_owner_ssh_pair`

### Authorize same-origin component-scoped VNC HTTP and binary WebSocket access

- Capability ID: `console.vm-vnc.scoped-proxy`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `ComponentVNCView and AppVMProfileView`
- 代码路径: `console/views/vm_vnc.py`, `console/utils/vm_vnc_proxy.py`, `console/utils/vm_vnc_proxy_relay.py`, `console/views/app_overview.py`, `console/urls/__init__.py`
- 测试路径: `console/tests/vm_vnc_proxy_test.py::VMVNCProxyTests`, `console/tests/vm_detail_view_test.py::ScopedVNCDetailContractTests`

### 批量虚拟机构建保留镜像源

- Capability ID: `console.vm.bulk-build-source`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app_actions.app_manage.AppManageService.deploy_services_info`
- 代码路径: `console/services/app_actions/app_manage.py`
- 测试路径: `console/tests/app_manage_test.py::AppManageBulkVMBuildTests`

### 在虚拟机磁盘布局中保留 PVC 扩容观察字段

- Capability ID: `console.vm.disk-expansion-runtime-projection`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.virtual_machine.VirtualMachineService._build_vm_volume_disk_items`
- 代码路径: `console/services/virtual_machine.py`
- 测试路径: `console/tests/vm_disk_expansion_projection_test.py::VMDiskExpansionProjectionTests`

### Volume mode preserves exact integer policy

- Capability ID: `console.volume.exact-integer-mode`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `package_function`
- 业务入口: `console.views.app_config.app_volume.ensure_volume_mode`
- 代码路径: `console/views/app_config/app_volume.py`
- 测试路径: `console/tests/quality_gate_regression_test.py::ExactVolumeModeTests`

### 自定义部署回调在组件已删除时返回 404

- Capability ID: `console.webhook.custom-deploy-missing-component`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.webhook.CustomWebHooksDeploy.post`
- 代码路径: `console/views/webhook.py`
- 测试路径: `console/tests/custom_webhook_test.py::CustomWebhookDeployTests.test_post_returns_not_found_before_reading_key_for_deleted_component`, `console/tests/custom_webhook_test.py::CustomWebhookDeployTests.test_post_still_rejects_invalid_key_for_existing_component`

### 应用关联的团队不存在时返回404错误

- Capability ID: `openapi.app-service.team-not-found`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `openapi.services.app_service.AppService.get_app_services_and_status`
- 代码路径: `openapi/services/app_service.py`
- 测试路径: `console/tests/openapi_app_service_team_not_found_test.py::AppServiceTeamNotFoundTest`

### OpenAPI 创建第三方 api 组件时生成密钥

- Capability ID: `openapi.app.create-third-component-deploy-key`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `openapi.views.apps.apps.CreateThirdComponentView.post`
- 代码路径: `openapi/views/apps/apps.py`, `console/repositories/deploy_repo.py`
- 测试路径: `console/tests/openapi_third_component_deploy_repo_test.py::ThirdComponentDeployRepoTest.test_deploy_repo_is_the_singleton_not_the_module`

### OpenAPI 关闭团队全部应用

- Capability ID: `openapi.app.team-apps-close`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `openapi.views.apps.apps.TeamAppsCloseView.post`
- 代码路径: `openapi/views/apps/apps.py`
- 测试路径: `console/tests/openapi_team_apps_close_test.py::TeamAppsCloseTest.test_post_unpacks_three_return_values_from_batch_action`

### 团队未在该集群中初始化时返回409错误

- Capability ID: `openapi.base.team-not-initialized-in-region`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `openapi.views.base.TeamAPIView.initial`
- 代码路径: `openapi/views/base.py`, `openapi/views/exceptions.py`
- 测试路径: `console/tests/openapi_base_team_region_init_test.py::TeamAPIViewRegionInitTest`

### OpenAPI 企业组件状态总览

- Capability ID: `openapi.enterprise.service-overview`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `openapi.views.enterprise_view.ServiceOverview.get`
- 代码路径: `openapi/views/enterprise_view.py`, `console/services/service_overview.py`
- 测试路径: `console/tests/openapi_service_overview_import_test.py::ServiceOverviewImportTest.test_service_overview_singleton_is_resolvable`

### HTTP 策略高级配置服务层默认缺失 set_headers

- Capability ID: `openapi.service-config.domain-set-headers-service-default`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app_config.domain_service.DomainService.update_http_rule_config`
- 代码路径: `console/services/app_config/domain_service.py`
- 测试路径: `console/tests/openapi_service_config_validation_test.py::OpenAPIServiceConfigValidationTest.test_http_rule_config_defaults_missing_set_headers_in_service`

### OpenAPI 组件环境变量备注可省略

- Capability ID: `openapi.service-config.env-note-optional`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app_config.env_service.AppEnvVarService.update_or_create_envs`
- 代码路径: `console/services/app_config/env_service.py`, `openapi/serializer/app_serializer.py`
- 测试路径: `console/tests/openapi_service_config_validation_test.py::OpenAPIServiceConfigValidationTest.test_update_or_create_envs_defaults_missing_note`

### OpenAPI HTTP 网关 set_headers 可省略

- Capability ID: `openapi.service-config.http-set-headers-optional`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `openapi.serializer.gateway_serializer.HTTPConfiguration`
- 代码路径: `openapi/serializer/gateway_serializer.py`
- 测试路径: `console/tests/openapi_service_config_validation_test.py::OpenAPIServiceConfigValidationTest.test_http_configuration_defaults_missing_set_headers`

### OpenAPI 组件端口别名可留空自动生成

- Capability ID: `openapi.service-config.port-alias-blank`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `openapi.serializer.app_serializer.ComponentPortReqSerializers`
- 代码路径: `openapi/serializer/app_serializer.py`
- 测试路径: `console/tests/openapi_service_config_validation_test.py::OpenAPIServiceConfigValidationTest.test_component_port_serializer_allows_blank_alias_for_auto_generation`

### OpenAPI 开启组件外部端口时解析应用上下文

- Capability ID: `openapi.service-config.port-open-outer-app-context`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app_config.port_service.AppPortService.manage_port`
- 代码路径: `console/services/app_config/port_service.py`
- 测试路径: `console/tests/openapi_service_config_validation_test.py::OpenAPIServiceConfigValidationTest.test_manage_port_resolves_app_when_opening_outer_port`

### OpenAPI 参数校验错误不返回 traceback

- Capability ID: `openapi.service-config.validation-error-shape`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `package_function`
- 业务入口: `console.views.base.custom_exception_handler`
- 代码路径: `console/views/base.py`
- 测试路径: `console/tests/openapi_service_config_validation_test.py::OpenAPIServiceConfigValidationTest.test_validation_error_response_does_not_expose_traceback`

### OpenAPI 删除团队时正确透出业务异常

- Capability ID: `openapi.team.delete-error-propagation`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `openapi.views.team_view.TeamInfo.delete`
- 代码路径: `openapi/views/team_view.py`
- 测试路径: `console/tests/openapi_team_delete_except_test.py::TeamDeleteExceptTest.test_service_error_propagates_instead_of_typeerror`

### 读取保存及构建提交保持自动版本来源

- Capability ID: `rainbond-console.cnb-runtime.default-consistency`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `CNB check/create/build env and build submission`
- 代码路径: `console/utils/cnb_build.py`, `console/services/service_services.py`, `console/services/app_check_service.py`, `console/services/app_actions/app_manage.py`, `console/services/source_component_service.py`, `console/views/app_config/app_env.py`, `console/views/app_create/app_check.py`
- 测试路径: `console/tests/cnb_default_consistency_test.py`, `console/tests/cnb_default_entrypoints_test.py`

### 交付模板安装及磁盘编辑时保留捕获系统盘控制器

- Capability ID: `rainbond-console.delivery.vm-boot-hardware`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `console.services.vm_delivery_preparation.captured_component`
- 代码路径: `console/services/vm_delivery_preparation.py`, `console/services/virtual_machine.py`, `console/services/market_app/new_components.py`
- 测试路径: `console/tests/vm_delivery_boot_metadata_test.py::VMDeliveryBootMetadataTest`, `console/tests/vm_delivery_preparation_test.py::VMDeliveryPreparationRegressionTest`

### VM delivery preparation freezes capture artifacts and preserves container delivery

- Capability ID: `rainbond-console.delivery.vm-current-disk-preparation`
- 状态: `active`
- 测试类型: `integration`
- 接口类型: `workflow`
- 业务入口: `console.services.vm_delivery_preparation.VMDeliveryPreparation`
- 代码路径: `console/services/vm_delivery_preparation.py`, `console/services/delivery_gateway.py`, `console/services/delivery_templates.py`, `console/services/delivery_worker.py`, `console/views/delivery_templates.py`, `www/apiclient/regionapi.py`, `console/views/cleanup_inventory.py`
- 测试路径: `console/tests/vm_delivery_preparation_test.py::VMDeliveryPreparationRegressionTest.test_vm_delivery_lifecycle`, `console/tests/vm_delivery_preparation_test.py::VMDeliveryPreparationRegressionTest.test_preparation_view_requires_application_write_scope_and_returns_a_task`, `console/tests/vm_delivery_preparation_test.py::VMDeliveryPreparationRegressionTest.test_region_capture_client_matches_scoped_methods_and_bounded_timeouts`, `console/tests/vm_delivery_preparation_test.py::VMDeliveryPreparationRegressionTest.test_gateway_supports_default_region_and_configured_delivery_registries`

### VM disk layout accepts container disk CD-ROM media

- Capability ID: `rainbond-console.vm-disks.container-disk-cdrom`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.virtual_machine.VirtualMachineService.validate_vm_disk_layout`
- 代码路径: `console/services/virtual_machine.py`
- 测试路径: `console/tests/vm_create_flow_regression_test.py::VMCreateFlowRegressionUnitTests.test_validate_vm_disk_layout_accepts_container_disk_cdrom`, `console/tests/vm_create_flow_regression_test.py::VMCreateFlowRegressionUnitTests.test_validate_vm_disk_layout_rejects_container_disk_without_image`

### 当 VM 运行时提示不完整时仍为 ISO 虚拟机磁盘列表补出安装光盘

- Capability ID: `rainbond-console.vm-disks.iso-installer-compat`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.virtual_machine.VirtualMachineService.list_vm_disks`
- 代码路径: `console/services/virtual_machine.py`
- 测试路径: `console/tests/vm_disk_installer_compat_test.py::VMInstallerMediaCompatUnitTests.test_get_vm_runtime_config_includes_boot_source_format`, `console/tests/vm_disk_installer_compat_test.py::VMInstallerMediaCompatUnitTests.test_list_vm_disks_falls_back_to_asset_format_for_legacy_iso_vm_without_runtime_hint`

### Keep verified native ISO visible after normal root volume save

- Capability ID: `rainbond-console.vm-disks.native-selected-iso-layout`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `workflow`
- 业务入口: `VirtualMachineService.list_vm_disks`
- 代码路径: `console/services/virtual_machine.py`
- 测试路径: `console/tests/vm_source_media_layout_test.py::VMSourceMediaLayoutTests::test_normal_root_volume_round_trip_keeps_native_selected_verified_iso_visible`

### 虚拟机资产就绪需要 ready 状态与镜像地址

- Capability ID: `rainbond-console.vm-export.asset-ready-storage-status`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.virtual_machine.VirtualMachineService.is_vm_asset_ready`
- 代码路径: `console/services/virtual_machine.py`
- 测试路径: `console/tests/vm_create_flow_regression_test.py`

### resolve_vm_volume_path 为虚拟机热迁移分配唯一磁盘路径

- Capability ID: `rainbond-console.vm-live-migration-unique-disk-path`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.app_config.volume_service.AppVolumeService.resolve_vm_volume_path`
- 代码路径: `console/services/app_config/volume_service.py`
- 测试路径: `console/tests/vm_live_migration_storage_test.py::VMLiveMigrationStorageTests.test_resolve_vm_volume_path_allocates_unique_disk_suffix_for_duplicate_vm_device_path`, `console/tests/vm_live_migration_storage_test.py::VMLiveMigrationStorageTests.test_resolve_vm_volume_path_keeps_existing_path_when_editing_same_vm_device_type`

### 从现有磁盘资产创建虚拟机时复用已就绪运行时镜像

- Capability ID: `rainbond-console.vm-run.disk-asset-create`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.app_create.vm_run.VMRunCreateView.post`
- 代码路径: `console/views/app_create/vm_run.py`, `console/services/virtual_machine.py`, `console/services/vm_boot_source.py`
- 测试路径: `console/tests/vm_asset_instantiation_test.py::VMAssetInstantiationTests::test_vm_run_create_from_existing_disk_asset_reuses_ready_runtime_image`, `console/tests/vm_asset_instantiation_test.py::VMAssetInstantiationTests::test_vm_run_create_uses_requested_format_for_suffixless_existing_disk_asset_import`

### resolve_vm_boot_mode 对 Windows ISO 忽略过期资产启动模式

- Capability ID: `rainbond-console.vm-run.vm-export-ignore-stale-boot-mode`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.virtual_machine.VirtualMachineService.resolve_vm_boot_mode`
- 代码路径: `console/services/virtual_machine.py`
- 测试路径: `console/tests/vm_create_flow_regression_test.py`

### 虚拟机运行创建支持多磁盘资产实例化

- Capability ID: `rainbond-console.vm-run.vm-export-multi-disk-create`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.app_create.vm_run.VMRunCreateView.post`
- 代码路径: `console/views/app_create/vm_run.py`
- 测试路径: `console/tests/vm_asset_instantiation_test.py`

### 已验证桌面磁盘制品复用无需原始来源

- Capability ID: `rainbond-console.vm-source.qualified-existing-artifact`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `view_endpoint`
- 业务入口: `console.views.app_create.vm_run.VMRunCreateView.post`
- 代码路径: `console/views/app_create/vm_run.py`, `console/services/virtual_machine.py`
- 测试路径: `console/tests/vm_qualified_existing_test.py`

### 按可信构建媒体投影启动类型并保留原始来源

- Capability ID: `rainbond-console.vm-source.trusted-media`
- 状态: `active`
- 测试类型: `regression`
- 接口类型: `service_method`
- 业务入口: `console.services.virtual_machine.VirtualMachineService._resolve_vm_source_media`
- 代码路径: `console/services/app.py`, `console/services/virtual_machine.py`, `console/views/service_version.py`, `www/apiclient/regionapi.py`
- 测试路径: `console/tests/vm_source_media_test.py`, `console/tests/vm_source_media_layout_test.py`
