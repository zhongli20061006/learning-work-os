"""Frozen v0.3 schema for revisions 0004-0006. Never derives DDL at runtime."""

NEW_TABLES = ('agent_definition',
 'artifact_version',
 'assessment',
 'context_snapshot',
 'domain_import_map',
 'graph_edge',
 'graph_version_node',
 'learning_graph',
 'learning_graph_version',
 'learning_node',
 'learning_node_revision',
 'local_user',
 'mastery_proposal',
 'mastery_state',
 'practice',
 'practice_attempt',
 'practice_coding_config',
 'session',
 'session_draft',
 'session_evidence',
 'space',
 'space_artifact',
 'space_material',
 'workspace')

RETAINED_TABLES = ('annotation',
 'approval',
 'artifact',
 'budget',
 'execution_run',
 'material',
 'memory_candidate',
 'memory_entry',
 'message',
 'project',
 'prompt_version',
 'proposal',
 'provider_config',
 'run_event',
 'runtime_state',
 'task',
 'usage_record')

ADDITIONS = {'artifact': ('"origin_space_id" VARCHAR(36)',
              '"session_id" VARCHAR(36)',
              '"task_id" VARCHAR(36)',
              '"node_id" VARCHAR(36)',
              '"source_run_id" VARCHAR(36)',
              '"creator_kind" VARCHAR',
              '"creator_user_id" VARCHAR(36)',
              '"title" VARCHAR(200)',
              '"status" VARCHAR',
              '"visibility" VARCHAR',
              '"current_version_id" VARCHAR(36)',
              '"project_id" VARCHAR(36)'),
 'execution_run': ('"session_id" VARCHAR(36)',
                   '"context_snapshot_id" VARCHAR(36)',
                   '"agent_definition_id" VARCHAR(36)'),
 'memory_candidate': ('"user_id" VARCHAR(36)',
                      '"workspace_id" VARCHAR(36)',
                      '"session_id" VARCHAR(36)',
                      '"node_id" VARCHAR(36)',
                      '"origin" JSON',
                      '"confidence" FLOAT'),
 'memory_entry': ('"user_id" VARCHAR(36)',
                  '"workspace_id" VARCHAR(36)',
                  '"session_id" VARCHAR(36)',
                  '"node_id" VARCHAR(36)',
                  '"origin" JSON',
                  '"confidence" FLOAT',
                  '"status" VARCHAR'),
 'message': ('"session_id" VARCHAR(36)',
             '"legacy_conversation_id" VARCHAR',
             '"seq" INTEGER',
             '"context_snapshot_id" VARCHAR(36)',
             '"request_id" VARCHAR'),
 'project': ('"workspace_id" VARCHAR(36)', '"description" TEXT', '"status" VARCHAR'),
 'proposal': ('"space_id" VARCHAR(36)', '"delivery_space_id" VARCHAR(36)', '"session_id" VARCHAR(36)'),
 'task': ('"space_id" VARCHAR(36)', '"session_id" VARCHAR(36)')}

COLUMNS = {'agent_definition': ('role',
                      'version',
                      'context_policy',
                      'tool_policy',
                      'prompt_purposes',
                      'status',
                      'id',
                      'created_at',
                      'updated_at'),
 'annotation': ('material_id', 'path', 'start_line', 'end_line', 'note', 'id', 'created_at', 'updated_at'),
 'approval': ('run_id',
              'request_id',
              'kind',
              'payload',
              'status',
              'decision',
              'id',
              'created_at',
              'updated_at'),
 'artifact': ('origin_space_id',
              'session_id',
              'task_id',
              'node_id',
              'source_run_id',
              'creator_kind',
              'creator_user_id',
              'kind',
              'title',
              'status',
              'visibility',
              'current_version_id',
              'project_id',
              'id',
              'created_at',
              'updated_at'),
 'artifact_version': ('artifact_id',
                      'version',
                      'content',
                      'file_relpath',
                      'content_hash',
                      'source_run_id',
                      'id',
                      'created_at',
                      'updated_at'),
 'assessment': ('node_id',
                'node_revision_id',
                'session_id',
                'attempt_id',
                'context_snapshot_id',
                'kind',
                'findings',
                'source_run_id',
                'confirmed_by_user',
                'confirmation_revision',
                'confirmed_at',
                'project_id',
                'id',
                'created_at',
                'updated_at'),
 'budget': ('day', 'used_tokens', 'reserved_tokens', 'id', 'created_at', 'updated_at'),
 'context_snapshot': ('scope',
                      'space_id',
                      'session_id',
                      'focus',
                      'resolved_context',
                      'evidence_refs',
                      'source',
                      'project_id',
                      'id',
                      'created_at',
                      'updated_at'),
 'domain_import_map': ('source_table',
                       'source_key',
                       'target_type',
                       'target_id',
                       'project_id',
                       'mapping_status',
                       'details',
                       'id',
                       'created_at',
                       'updated_at'),
 'execution_run': ('kind',
                   'task_id',
                   'session_id',
                   'context_snapshot_id',
                   'agent_definition_id',
                   'status',
                   'input_data',
                   'result',
                   'error',
                   'permission_level',
                   'cancel_requested',
                   'workspace_path',
                   'codex_thread_id',
                   'worker_id',
                   'project_id',
                   'id',
                   'created_at',
                   'updated_at'),
 'graph_edge': ('graph_version_id',
                'source_node_id',
                'target_node_id',
                'kind',
                'id',
                'created_at',
                'updated_at'),
 'graph_version_node': ('graph_version_id',
                        'node_id',
                        'node_revision_id',
                        'position',
                        'id',
                        'created_at',
                        'updated_at'),
 'learning_graph': ('space_id', 'goal', 'active_version_id', 'id', 'created_at', 'updated_at'),
 'learning_graph_version': ('graph_id',
                            'version',
                            'status',
                            'source',
                            'base_version_id',
                            'id',
                            'created_at',
                            'updated_at'),
 'learning_node': ('graph_id', 'project_id', 'id', 'created_at', 'updated_at'),
 'learning_node_revision': ('node_id',
                            'revision',
                            'competency_version',
                            'title',
                            'objective',
                            'knowledge_points',
                            'id',
                            'created_at',
                            'updated_at'),
 'local_user': ('name', 'id', 'created_at', 'updated_at'),
 'mastery_proposal': ('node_id',
                      'competency_version',
                      'assessment_id',
                      'base_mastery_revision',
                      'suggested_level',
                      'reason',
                      'status',
                      'id',
                      'created_at',
                      'updated_at'),
 'mastery_state': ('user_id',
                   'node_id',
                   'competency_version',
                   'level',
                   'revision',
                   'source',
                   'confirmed_at',
                   'project_id',
                   'id',
                   'created_at',
                   'updated_at'),
 'material': ('title',
              'source_path',
              'snapshot_path',
              'manifest',
              'analysis',
              'project_id',
              'id',
              'created_at',
              'updated_at'),
 'memory_candidate': ('user_id',
                      'workspace_id',
                      'session_id',
                      'node_id',
                      'layer',
                      'content',
                      'source',
                      'origin',
                      'confidence',
                      'status',
                      'memory_entry_id',
                      'project_id',
                      'id',
                      'created_at',
                      'updated_at'),
 'memory_entry': ('project_id',
                  'user_id',
                  'workspace_id',
                  'session_id',
                  'node_id',
                  'layer',
                  'content',
                  'source',
                  'origin',
                  'confidence',
                  'candidate_id',
                  'history',
                  'deleted',
                  'status',
                  'id',
                  'created_at',
                  'updated_at'),
 'message': ('session_id',
             'legacy_conversation_id',
             'seq',
             'context_snapshot_id',
             'request_id',
             'role',
             'content',
             'run_id',
             'id',
             'created_at',
             'updated_at'),
 'practice': ('space_id',
              'node_id',
              'node_revision_id',
              'title',
              'instructions',
              'type',
              'difficulty',
              'source',
              'source_run_id',
              'project_id',
              'id',
              'created_at',
              'updated_at'),
 'practice_attempt': ('practice_id',
                      'session_id',
                      'context_snapshot_id',
                      'submission',
                      'run_id',
                      'status',
                      'stdout',
                      'stderr',
                      'exit_code',
                      'id',
                      'created_at',
                      'updated_at'),
 'practice_coding_config': ('practice_id', 'language', 'runner', 'starter_code', 'solution', 'test_code'),
 'project': ('workspace_id',
             'title',
             'description',
             'goal',
             'stage',
             'status',
             'id',
             'created_at',
             'updated_at'),
 'prompt_version': ('purpose', 'version', 'content', 'id', 'created_at', 'updated_at'),
 'proposal': ('space_id',
              'delivery_space_id',
              'session_id',
              'title',
              'goal',
              'background',
              'hypothesis',
              'method',
              'risks',
              'acceptance_criteria',
              'material_id',
              'status',
              'version',
              'project_id',
              'id',
              'created_at',
              'updated_at'),
 'provider_config': ('provider',
                     'model',
                     'daily_token_limit',
                     'run_token_limit',
                     'max_output_tokens',
                     'input_price',
                     'cached_price',
                     'output_price',
                     'price_date',
                     'id',
                     'created_at',
                     'updated_at'),
 'run_event': ('run_id', 'seq', 'type', 'payload', 'id', 'created_at', 'updated_at'),
 'runtime_state': ('key', 'value', 'updated_at'),
 'session': ('space_id',
             'title',
             'status',
             'revision',
             'current_focus',
             'summary',
             'project_id',
             'id',
             'created_at',
             'updated_at'),
 'session_draft': ('session_id',
                   'kind',
                   'target_id',
                   'content',
                   'revision',
                   'id',
                   'created_at',
                   'updated_at'),
 'session_evidence': ('session_id', 'assessment_id', 'id', 'created_at', 'updated_at'),
 'space': ('name',
           'preset',
           'capabilities',
           'status',
           'revision',
           'project_id',
           'id',
           'created_at',
           'updated_at'),
 'space_artifact': ('space_id', 'artifact_id', 'id', 'created_at', 'updated_at'),
 'space_material': ('space_id', 'material_id', 'id', 'created_at', 'updated_at'),
 'task': ('space_id',
          'session_id',
          'proposal_id',
          'title',
          'instructions',
          'acceptance_criteria',
          'status',
          'project_id',
          'id',
          'created_at',
          'updated_at'),
 'usage_record': ('request_id',
                  'project_id',
                  'run_id',
                  'purpose',
                  'model',
                  'status',
                  'input_tokens',
                  'cached_tokens',
                  'output_tokens',
                  'reserved_tokens',
                  'cost',
                  'price_date',
                  'price_snapshot',
                  'request_payload',
                  'response_payload',
                  'prompt_version_id',
                  'id',
                  'created_at',
                  'updated_at'),
 'workspace': ('owner_user_id', 'name', 'id', 'created_at', 'updated_at')}

TABLE_SQL = {'agent_definition': 'CREATE TABLE agent_definition (\n'
                     '\trole VARCHAR NOT NULL, \n'
                     '\tversion INTEGER NOT NULL, \n'
                     '\tcontext_policy JSON NOT NULL, \n'
                     '\ttool_policy JSON NOT NULL, \n'
                     '\tprompt_purposes JSON NOT NULL, \n'
                     '\tstatus VARCHAR NOT NULL, \n'
                     '\tid VARCHAR(36) NOT NULL, \n'
                     '\tcreated_at VARCHAR NOT NULL, \n'
                     '\tupdated_at VARCHAR NOT NULL, \n'
                     '\tCONSTRAINT pk_agent_definition PRIMARY KEY (id), \n'
                     '\tCONSTRAINT uq_agent_role_version UNIQUE (role, version), \n'
                     "\tCONSTRAINT ck_agent_definition_role CHECK (role IN ('tutor','coder','navigator')), \n"
                     "\tCONSTRAINT ck_agent_definition_status CHECK (status IN ('active','retired'))\n"
                     ')',
 'annotation': 'CREATE TABLE annotation (\n'
               '\tmaterial_id VARCHAR(36) NOT NULL, \n'
               '\tpath TEXT NOT NULL, \n'
               '\tstart_line INTEGER NOT NULL, \n'
               '\tend_line INTEGER NOT NULL, \n'
               '\tnote TEXT NOT NULL, \n'
               '\tid VARCHAR(36) NOT NULL, \n'
               '\tcreated_at VARCHAR NOT NULL, \n'
               '\tupdated_at VARCHAR NOT NULL, \n'
               '\tCONSTRAINT pk_annotation PRIMARY KEY (id), \n'
               '\tCONSTRAINT fk_annotation_material_id_material FOREIGN KEY(material_id) REFERENCES material '
               '(id) ON DELETE CASCADE\n'
               ')',
 'approval': 'CREATE TABLE approval (\n'
             '\trun_id VARCHAR(36) NOT NULL, \n'
             '\trequest_id VARCHAR NOT NULL, \n'
             '\tkind VARCHAR NOT NULL, \n'
             '\tpayload JSON NOT NULL, \n'
             '\tstatus VARCHAR NOT NULL, \n'
             '\tdecision VARCHAR, \n'
             '\tid VARCHAR(36) NOT NULL, \n'
             '\tcreated_at VARCHAR NOT NULL, \n'
             '\tupdated_at VARCHAR NOT NULL, \n'
             '\tCONSTRAINT pk_approval PRIMARY KEY (id), \n'
             '\tCONSTRAINT fk_approval_run_id_execution_run FOREIGN KEY(run_id) REFERENCES execution_run '
             '(id) ON DELETE CASCADE\n'
             ')',
 'artifact': 'CREATE TABLE artifact (\n'
             '\torigin_space_id VARCHAR(36), \n'
             '\tsession_id VARCHAR(36), \n'
             '\ttask_id VARCHAR(36), \n'
             '\tnode_id VARCHAR(36), \n'
             '\tsource_run_id VARCHAR(36), \n'
             '\tcreator_kind VARCHAR NOT NULL, \n'
             '\tcreator_user_id VARCHAR(36), \n'
             '\tkind VARCHAR NOT NULL, \n'
             '\ttitle VARCHAR(200) NOT NULL, \n'
             '\tstatus VARCHAR NOT NULL, \n'
             '\tvisibility VARCHAR NOT NULL, \n'
             '\tcurrent_version_id VARCHAR(36), \n'
             '\tproject_id VARCHAR(36) NOT NULL, \n'
             '\tid VARCHAR(36) NOT NULL, \n'
             '\tcreated_at VARCHAR NOT NULL, \n'
             '\tupdated_at VARCHAR NOT NULL, \n'
             '\tCONSTRAINT pk_artifact PRIMARY KEY (id), \n'
             "\tCONSTRAINT ck_artifact_status CHECK (status IN ('draft','accepted')), \n"
             "\tCONSTRAINT ck_artifact_visibility CHECK (visibility IN ('run_only','project')), \n"
             "\tCONSTRAINT ck_artifact_creator_kind CHECK (creator_kind IN ('user','agent','legacy')), \n"
             '\tCONSTRAINT fk_artifact_origin_space_id_space FOREIGN KEY(origin_space_id) REFERENCES space '
             '(id) ON DELETE SET NULL, \n'
             '\tCONSTRAINT fk_artifact_session_id_session FOREIGN KEY(session_id) REFERENCES session (id) ON '
             'DELETE SET NULL, \n'
             '\tCONSTRAINT fk_artifact_task_id_task FOREIGN KEY(task_id) REFERENCES task (id) ON DELETE SET '
             'NULL, \n'
             '\tCONSTRAINT fk_artifact_node_id_learning_node FOREIGN KEY(node_id) REFERENCES learning_node '
             '(id) ON DELETE SET NULL, \n'
             '\tCONSTRAINT fk_artifact_source_run_id_execution_run FOREIGN KEY(source_run_id) REFERENCES '
             'execution_run (id) ON DELETE SET NULL, \n'
             '\tCONSTRAINT fk_artifact_creator_user_id_local_user FOREIGN KEY(creator_user_id) REFERENCES '
             'local_user (id), \n'
             '\tCONSTRAINT fk_artifact_current_version_id_artifact_version FOREIGN KEY(current_version_id) '
             'REFERENCES artifact_version (id), \n'
             '\tCONSTRAINT fk_artifact_project_id_project FOREIGN KEY(project_id) REFERENCES project (id) ON '
             'DELETE CASCADE\n'
             ')',
 'artifact_version': 'CREATE TABLE artifact_version (\n'
                     '\tartifact_id VARCHAR(36) NOT NULL, \n'
                     '\tversion INTEGER NOT NULL, \n'
                     '\tcontent TEXT, \n'
                     '\tfile_relpath TEXT, \n'
                     '\tcontent_hash VARCHAR NOT NULL, \n'
                     '\tsource_run_id VARCHAR(36), \n'
                     '\tid VARCHAR(36) NOT NULL, \n'
                     '\tcreated_at VARCHAR NOT NULL, \n'
                     '\tupdated_at VARCHAR NOT NULL, \n'
                     '\tCONSTRAINT pk_artifact_version PRIMARY KEY (id), \n'
                     '\tCONSTRAINT uq_artifact_version_number UNIQUE (artifact_id, version), \n'
                     '\tCONSTRAINT ck_artifact_version_version CHECK (version >= 1), \n'
                     '\tCONSTRAINT fk_artifact_version_artifact_id_artifact FOREIGN KEY(artifact_id) '
                     'REFERENCES artifact (id) ON DELETE CASCADE, \n'
                     '\tCONSTRAINT fk_artifact_version_source_run_id_execution_run FOREIGN '
                     'KEY(source_run_id) REFERENCES execution_run (id) ON DELETE SET NULL\n'
                     ')',
 'assessment': 'CREATE TABLE assessment (\n'
               '\tnode_id VARCHAR(36), \n'
               '\tnode_revision_id VARCHAR(36), \n'
               '\tsession_id VARCHAR(36), \n'
               '\tattempt_id VARCHAR(36), \n'
               '\tcontext_snapshot_id VARCHAR(36), \n'
               '\tkind VARCHAR NOT NULL, \n'
               '\tfindings JSON NOT NULL, \n'
               '\tsource_run_id VARCHAR(36), \n'
               '\tconfirmed_by_user BOOLEAN NOT NULL, \n'
               '\tconfirmation_revision INTEGER NOT NULL, \n'
               '\tconfirmed_at VARCHAR, \n'
               '\tproject_id VARCHAR(36) NOT NULL, \n'
               '\tid VARCHAR(36) NOT NULL, \n'
               '\tcreated_at VARCHAR NOT NULL, \n'
               '\tupdated_at VARCHAR NOT NULL, \n'
               '\tCONSTRAINT pk_assessment PRIMARY KEY (id), \n'
               '\tCONSTRAINT ck_assessment_kind CHECK (kind IN '
               "('practice_test','tutor_evaluation','self_report','legacy_import')), \n"
               '\tCONSTRAINT ck_assessment_confirmation_revision CHECK (confirmation_revision >= 1), \n'
               '\tCONSTRAINT fk_assessment_node_id_learning_node FOREIGN KEY(node_id) REFERENCES '
               'learning_node (id) ON DELETE SET NULL, \n'
               '\tCONSTRAINT fk_assessment_node_revision_id_learning_node_revision FOREIGN '
               'KEY(node_revision_id) REFERENCES learning_node_revision (id) ON DELETE SET NULL, \n'
               '\tCONSTRAINT fk_assessment_session_id_session FOREIGN KEY(session_id) REFERENCES session '
               '(id) ON DELETE SET NULL, \n'
               '\tCONSTRAINT fk_assessment_attempt_id_practice_attempt FOREIGN KEY(attempt_id) REFERENCES '
               'practice_attempt (id) ON DELETE SET NULL, \n'
               '\tCONSTRAINT fk_assessment_context_snapshot_id_context_snapshot FOREIGN '
               'KEY(context_snapshot_id) REFERENCES context_snapshot (id) ON DELETE SET NULL, \n'
               '\tCONSTRAINT fk_assessment_source_run_id_execution_run FOREIGN KEY(source_run_id) REFERENCES '
               'execution_run (id) ON DELETE SET NULL, \n'
               '\tCONSTRAINT fk_assessment_project_id_project FOREIGN KEY(project_id) REFERENCES project '
               '(id) ON DELETE CASCADE\n'
               ')',
 'budget': 'CREATE TABLE budget (\n'
           '\tday VARCHAR NOT NULL, \n'
           '\tused_tokens INTEGER NOT NULL, \n'
           '\treserved_tokens INTEGER NOT NULL, \n'
           '\tid VARCHAR(36) NOT NULL, \n'
           '\tcreated_at VARCHAR NOT NULL, \n'
           '\tupdated_at VARCHAR NOT NULL, \n'
           '\tCONSTRAINT pk_budget PRIMARY KEY (id), \n'
           '\tCONSTRAINT uq_budget_day UNIQUE (day)\n'
           ')',
 'context_snapshot': 'CREATE TABLE context_snapshot (\n'
                     '\tscope VARCHAR NOT NULL, \n'
                     '\tspace_id VARCHAR(36), \n'
                     '\tsession_id VARCHAR(36), \n'
                     '\tfocus JSON NOT NULL, \n'
                     '\tresolved_context JSON NOT NULL, \n'
                     '\tevidence_refs JSON NOT NULL, \n'
                     '\tsource VARCHAR NOT NULL, \n'
                     '\tproject_id VARCHAR(36) NOT NULL, \n'
                     '\tid VARCHAR(36) NOT NULL, \n'
                     '\tcreated_at VARCHAR NOT NULL, \n'
                     '\tupdated_at VARCHAR NOT NULL, \n'
                     '\tCONSTRAINT pk_context_snapshot PRIMARY KEY (id), \n'
                     "\tCONSTRAINT ck_context_snapshot_scope_bindings CHECK ((scope='project' AND space_id "
                     "IS NULL AND session_id IS NULL) OR (scope='space' AND space_id IS NOT NULL AND "
                     "session_id IS NULL) OR (scope='session' AND space_id IS NOT NULL AND session_id IS NOT "
                     'NULL)), \n'
                     '\tCONSTRAINT fk_context_snapshot_space_id_space FOREIGN KEY(space_id) REFERENCES space '
                     '(id) ON DELETE CASCADE, \n'
                     '\tCONSTRAINT fk_context_snapshot_session_id_session FOREIGN KEY(session_id) REFERENCES '
                     'session (id) ON DELETE CASCADE, \n'
                     '\tCONSTRAINT fk_context_snapshot_project_id_project FOREIGN KEY(project_id) REFERENCES '
                     'project (id) ON DELETE CASCADE\n'
                     ')',
 'domain_import_map': 'CREATE TABLE domain_import_map (\n'
                      '\tsource_table VARCHAR NOT NULL, \n'
                      '\tsource_key TEXT NOT NULL, \n'
                      '\ttarget_type VARCHAR NOT NULL, \n'
                      '\ttarget_id VARCHAR, \n'
                      '\tproject_id VARCHAR(36), \n'
                      '\tmapping_status VARCHAR NOT NULL, \n'
                      '\tdetails JSON NOT NULL, \n'
                      '\tid VARCHAR(36) NOT NULL, \n'
                      '\tcreated_at VARCHAR NOT NULL, \n'
                      '\tupdated_at VARCHAR NOT NULL, \n'
                      '\tCONSTRAINT pk_domain_import_map PRIMARY KEY (id), \n'
                      '\tCONSTRAINT uq_domain_import_source_target UNIQUE (source_table, source_key, '
                      'target_type), \n'
                      '\tCONSTRAINT fk_domain_import_map_project_id_project FOREIGN KEY(project_id) '
                      'REFERENCES project (id) ON DELETE CASCADE\n'
                      ')',
 'execution_run': 'CREATE TABLE execution_run (\n'
                  '\tkind VARCHAR NOT NULL, \n'
                  '\ttask_id VARCHAR(36), \n'
                  '\tsession_id VARCHAR(36), \n'
                  '\tcontext_snapshot_id VARCHAR(36), \n'
                  '\tagent_definition_id VARCHAR(36), \n'
                  '\tstatus VARCHAR NOT NULL, \n'
                  '\tinput_data JSON NOT NULL, \n'
                  '\tresult JSON NOT NULL, \n'
                  '\terror TEXT, \n'
                  '\tpermission_level INTEGER NOT NULL, \n'
                  '\tcancel_requested BOOLEAN NOT NULL, \n'
                  '\tworkspace_path TEXT, \n'
                  '\tcodex_thread_id VARCHAR, \n'
                  '\tworker_id VARCHAR, \n'
                  '\tproject_id VARCHAR(36) NOT NULL, \n'
                  '\tid VARCHAR(36) NOT NULL, \n'
                  '\tcreated_at VARCHAR NOT NULL, \n'
                  '\tupdated_at VARCHAR NOT NULL, \n'
                  '\tCONSTRAINT pk_execution_run PRIMARY KEY (id), \n'
                  '\tCONSTRAINT fk_execution_run_task_id_task FOREIGN KEY(task_id) REFERENCES task (id), \n'
                  '\tCONSTRAINT fk_execution_run_session_id_session FOREIGN KEY(session_id) REFERENCES '
                  'session (id) ON DELETE SET NULL, \n'
                  '\tCONSTRAINT fk_execution_run_context_snapshot_id_context_snapshot FOREIGN '
                  'KEY(context_snapshot_id) REFERENCES context_snapshot (id) ON DELETE SET NULL, \n'
                  '\tCONSTRAINT fk_execution_run_agent_definition_id_agent_definition FOREIGN '
                  'KEY(agent_definition_id) REFERENCES agent_definition (id), \n'
                  '\tCONSTRAINT fk_execution_run_project_id_project FOREIGN KEY(project_id) REFERENCES '
                  'project (id) ON DELETE CASCADE\n'
                  ')',
 'graph_edge': 'CREATE TABLE graph_edge (\n'
               '\tgraph_version_id VARCHAR(36) NOT NULL, \n'
               '\tsource_node_id VARCHAR NOT NULL, \n'
               '\ttarget_node_id VARCHAR NOT NULL, \n'
               '\tkind VARCHAR NOT NULL, \n'
               '\tid VARCHAR(36) NOT NULL, \n'
               '\tcreated_at VARCHAR NOT NULL, \n'
               '\tupdated_at VARCHAR NOT NULL, \n'
               '\tCONSTRAINT pk_graph_edge PRIMARY KEY (id), \n'
               '\tCONSTRAINT uq_graph_edge_identity UNIQUE (graph_version_id, source_node_id, '
               'target_node_id, kind), \n'
               '\tCONSTRAINT fk_graph_edge_source_member FOREIGN KEY(graph_version_id, source_node_id) '
               'REFERENCES graph_version_node (graph_version_id, node_id) ON DELETE CASCADE, \n'
               '\tCONSTRAINT fk_graph_edge_target_member FOREIGN KEY(graph_version_id, target_node_id) '
               'REFERENCES graph_version_node (graph_version_id, node_id) ON DELETE CASCADE, \n'
               "\tCONSTRAINT ck_graph_edge_kind CHECK (kind IN ('contains','prerequisite')), \n"
               '\tCONSTRAINT ck_graph_edge_non_self CHECK (source_node_id != target_node_id), \n'
               '\tCONSTRAINT fk_graph_edge_graph_version_id_learning_graph_version FOREIGN '
               'KEY(graph_version_id) REFERENCES learning_graph_version (id) ON DELETE CASCADE\n'
               ')',
 'graph_version_node': 'CREATE TABLE graph_version_node (\n'
                       '\tgraph_version_id VARCHAR(36) NOT NULL, \n'
                       '\tnode_id VARCHAR(36) NOT NULL, \n'
                       '\tnode_revision_id VARCHAR NOT NULL, \n'
                       '\tposition INTEGER NOT NULL, \n'
                       '\tid VARCHAR(36) NOT NULL, \n'
                       '\tcreated_at VARCHAR NOT NULL, \n'
                       '\tupdated_at VARCHAR NOT NULL, \n'
                       '\tCONSTRAINT pk_graph_version_node PRIMARY KEY (id), \n'
                       '\tCONSTRAINT uq_graph_version_member UNIQUE (graph_version_id, node_id), \n'
                       '\tCONSTRAINT fk_graph_member_revision_identity FOREIGN KEY(node_revision_id, '
                       'node_id) REFERENCES learning_node_revision (id, node_id) ON DELETE CASCADE, \n'
                       '\tCONSTRAINT ck_graph_version_node_position CHECK (position >= 0), \n'
                       '\tCONSTRAINT fk_graph_version_node_graph_version_id_learning_graph_version FOREIGN '
                       'KEY(graph_version_id) REFERENCES learning_graph_version (id) ON DELETE CASCADE, \n'
                       '\tCONSTRAINT fk_graph_version_node_node_id_learning_node FOREIGN KEY(node_id) '
                       'REFERENCES learning_node (id) ON DELETE CASCADE\n'
                       ')',
 'learning_graph': 'CREATE TABLE learning_graph (\n'
                   '\tspace_id VARCHAR(36) NOT NULL, \n'
                   '\tgoal TEXT NOT NULL, \n'
                   '\tactive_version_id VARCHAR(36), \n'
                   '\tid VARCHAR(36) NOT NULL, \n'
                   '\tcreated_at VARCHAR NOT NULL, \n'
                   '\tupdated_at VARCHAR NOT NULL, \n'
                   '\tCONSTRAINT pk_learning_graph PRIMARY KEY (id), \n'
                   '\tCONSTRAINT uq_learning_graph_space_id UNIQUE (space_id), \n'
                   '\tCONSTRAINT fk_learning_graph_space_id_space FOREIGN KEY(space_id) REFERENCES space '
                   '(id) ON DELETE CASCADE, \n'
                   '\tCONSTRAINT fk_learning_graph_active_version_id_learning_graph_version FOREIGN '
                   'KEY(active_version_id) REFERENCES learning_graph_version (id)\n'
                   ')',
 'learning_graph_version': 'CREATE TABLE learning_graph_version (\n'
                           '\tgraph_id VARCHAR(36) NOT NULL, \n'
                           '\tversion INTEGER NOT NULL, \n'
                           '\tstatus VARCHAR NOT NULL, \n'
                           '\tsource VARCHAR NOT NULL, \n'
                           '\tbase_version_id VARCHAR(36), \n'
                           '\tid VARCHAR(36) NOT NULL, \n'
                           '\tcreated_at VARCHAR NOT NULL, \n'
                           '\tupdated_at VARCHAR NOT NULL, \n'
                           '\tCONSTRAINT pk_learning_graph_version PRIMARY KEY (id), \n'
                           '\tCONSTRAINT uq_graph_version_number UNIQUE (graph_id, version), \n'
                           '\tCONSTRAINT ck_learning_graph_version_status CHECK (status IN '
                           "('draft','confirmed','rejected')), \n"
                           '\tCONSTRAINT ck_learning_graph_version_version CHECK (version >= 1), \n'
                           '\tCONSTRAINT fk_learning_graph_version_graph_id_learning_graph FOREIGN '
                           'KEY(graph_id) REFERENCES learning_graph (id) ON DELETE CASCADE, \n'
                           '\tCONSTRAINT fk_learning_graph_version_base_version_id_learning_graph_version '
                           'FOREIGN KEY(base_version_id) REFERENCES learning_graph_version (id)\n'
                           ')',
 'learning_node': 'CREATE TABLE learning_node (\n'
                  '\tgraph_id VARCHAR(36) NOT NULL, \n'
                  '\tproject_id VARCHAR(36) NOT NULL, \n'
                  '\tid VARCHAR(36) NOT NULL, \n'
                  '\tcreated_at VARCHAR NOT NULL, \n'
                  '\tupdated_at VARCHAR NOT NULL, \n'
                  '\tCONSTRAINT pk_learning_node PRIMARY KEY (id), \n'
                  '\tCONSTRAINT fk_learning_node_graph_id_learning_graph FOREIGN KEY(graph_id) REFERENCES '
                  'learning_graph (id) ON DELETE CASCADE, \n'
                  '\tCONSTRAINT fk_learning_node_project_id_project FOREIGN KEY(project_id) REFERENCES '
                  'project (id) ON DELETE CASCADE\n'
                  ')',
 'learning_node_revision': 'CREATE TABLE learning_node_revision (\n'
                           '\tnode_id VARCHAR(36) NOT NULL, \n'
                           '\trevision INTEGER NOT NULL, \n'
                           '\tcompetency_version INTEGER NOT NULL, \n'
                           '\ttitle VARCHAR(200) NOT NULL, \n'
                           '\tobjective TEXT NOT NULL, \n'
                           '\tknowledge_points JSON NOT NULL, \n'
                           '\tid VARCHAR(36) NOT NULL, \n'
                           '\tcreated_at VARCHAR NOT NULL, \n'
                           '\tupdated_at VARCHAR NOT NULL, \n'
                           '\tCONSTRAINT pk_learning_node_revision PRIMARY KEY (id), \n'
                           '\tCONSTRAINT uq_node_revision_number UNIQUE (node_id, revision), \n'
                           '\tCONSTRAINT uq_node_revision_identity UNIQUE (id, node_id), \n'
                           '\tCONSTRAINT ck_learning_node_revision_positive_versions CHECK (revision >= 1 '
                           'AND competency_version >= 1), \n'
                           '\tCONSTRAINT fk_learning_node_revision_node_id_learning_node FOREIGN '
                           'KEY(node_id) REFERENCES learning_node (id) ON DELETE CASCADE\n'
                           ')',
 'local_user': 'CREATE TABLE local_user (\n'
               '\tname VARCHAR(200) NOT NULL, \n'
               '\tid VARCHAR(36) NOT NULL, \n'
               '\tcreated_at VARCHAR NOT NULL, \n'
               '\tupdated_at VARCHAR NOT NULL, \n'
               '\tCONSTRAINT pk_local_user PRIMARY KEY (id)\n'
               ')',
 'mastery_proposal': 'CREATE TABLE mastery_proposal (\n'
                     '\tnode_id VARCHAR(36) NOT NULL, \n'
                     '\tcompetency_version INTEGER NOT NULL, \n'
                     '\tassessment_id VARCHAR(36) NOT NULL, \n'
                     '\tbase_mastery_revision INTEGER NOT NULL, \n'
                     '\tsuggested_level VARCHAR NOT NULL, \n'
                     '\treason TEXT NOT NULL, \n'
                     '\tstatus VARCHAR NOT NULL, \n'
                     '\tid VARCHAR(36) NOT NULL, \n'
                     '\tcreated_at VARCHAR NOT NULL, \n'
                     '\tupdated_at VARCHAR NOT NULL, \n'
                     '\tCONSTRAINT pk_mastery_proposal PRIMARY KEY (id), \n'
                     '\tCONSTRAINT ck_mastery_proposal_status CHECK (status IN '
                     "('pending','confirmed','rejected')), \n"
                     '\tCONSTRAINT ck_mastery_proposal_suggested_level CHECK (suggested_level IN '
                     "('unknown','learning','understood','applied','mastered')), \n"
                     '\tCONSTRAINT fk_mastery_proposal_node_id_learning_node FOREIGN KEY(node_id) REFERENCES '
                     'learning_node (id) ON DELETE CASCADE, \n'
                     '\tCONSTRAINT fk_mastery_proposal_assessment_id_assessment FOREIGN KEY(assessment_id) '
                     'REFERENCES assessment (id) ON DELETE CASCADE\n'
                     ')',
 'mastery_state': 'CREATE TABLE mastery_state (\n'
                  '\tuser_id VARCHAR(36) NOT NULL, \n'
                  '\tnode_id VARCHAR(36) NOT NULL, \n'
                  '\tcompetency_version INTEGER NOT NULL, \n'
                  '\tlevel VARCHAR NOT NULL, \n'
                  '\trevision INTEGER NOT NULL, \n'
                  '\tsource VARCHAR NOT NULL, \n'
                  '\tconfirmed_at VARCHAR, \n'
                  '\tproject_id VARCHAR(36) NOT NULL, \n'
                  '\tid VARCHAR(36) NOT NULL, \n'
                  '\tcreated_at VARCHAR NOT NULL, \n'
                  '\tupdated_at VARCHAR NOT NULL, \n'
                  '\tCONSTRAINT pk_mastery_state PRIMARY KEY (id), \n'
                  '\tCONSTRAINT uq_mastery_user_node_competency UNIQUE (user_id, node_id, '
                  'competency_version), \n'
                  '\tCONSTRAINT ck_mastery_state_level CHECK (level IN '
                  "('unknown','learning','understood','applied','mastered')), \n"
                  '\tCONSTRAINT ck_mastery_state_positive_versions CHECK (revision >= 1 AND '
                  'competency_version >= 1), \n'
                  '\tCONSTRAINT fk_mastery_state_user_id_local_user FOREIGN KEY(user_id) REFERENCES '
                  'local_user (id), \n'
                  '\tCONSTRAINT fk_mastery_state_node_id_learning_node FOREIGN KEY(node_id) REFERENCES '
                  'learning_node (id) ON DELETE CASCADE, \n'
                  '\tCONSTRAINT fk_mastery_state_project_id_project FOREIGN KEY(project_id) REFERENCES '
                  'project (id) ON DELETE CASCADE\n'
                  ')',
 'material': 'CREATE TABLE material (\n'
             '\ttitle VARCHAR NOT NULL, \n'
             '\tsource_path TEXT NOT NULL, \n'
             '\tsnapshot_path TEXT NOT NULL, \n'
             '\tmanifest JSON NOT NULL, \n'
             '\tanalysis JSON NOT NULL, \n'
             '\tproject_id VARCHAR(36) NOT NULL, \n'
             '\tid VARCHAR(36) NOT NULL, \n'
             '\tcreated_at VARCHAR NOT NULL, \n'
             '\tupdated_at VARCHAR NOT NULL, \n'
             '\tCONSTRAINT pk_material PRIMARY KEY (id), \n'
             '\tCONSTRAINT fk_material_project_id_project FOREIGN KEY(project_id) REFERENCES project (id) ON '
             'DELETE CASCADE\n'
             ')',
 'memory_candidate': 'CREATE TABLE memory_candidate (\n'
                     '\tuser_id VARCHAR(36), \n'
                     '\tworkspace_id VARCHAR(36), \n'
                     '\tsession_id VARCHAR(36), \n'
                     '\tnode_id VARCHAR(36), \n'
                     '\tlayer VARCHAR NOT NULL, \n'
                     '\tcontent TEXT NOT NULL, \n'
                     '\tsource TEXT NOT NULL, \n'
                     '\torigin JSON NOT NULL, \n'
                     '\tconfidence FLOAT, \n'
                     '\tstatus VARCHAR NOT NULL, \n'
                     '\tmemory_entry_id VARCHAR, \n'
                     '\tproject_id VARCHAR(36) NOT NULL, \n'
                     '\tid VARCHAR(36) NOT NULL, \n'
                     '\tcreated_at VARCHAR NOT NULL, \n'
                     '\tupdated_at VARCHAR NOT NULL, \n'
                     '\tCONSTRAINT pk_memory_candidate PRIMARY KEY (id), \n'
                     '\tCONSTRAINT ck_memory_candidate_layer CHECK (layer IN '
                     "('personal','project','session','learning')), \n"
                     '\tCONSTRAINT ck_memory_candidate_status CHECK (status IN '
                     "('pending','confirmed','rejected')), \n"
                     '\tCONSTRAINT fk_memory_candidate_user_id_local_user FOREIGN KEY(user_id) REFERENCES '
                     'local_user (id), \n'
                     '\tCONSTRAINT fk_memory_candidate_workspace_id_workspace FOREIGN KEY(workspace_id) '
                     'REFERENCES workspace (id), \n'
                     '\tCONSTRAINT fk_memory_candidate_session_id_session FOREIGN KEY(session_id) REFERENCES '
                     'session (id) ON DELETE SET NULL, \n'
                     '\tCONSTRAINT fk_memory_candidate_node_id_learning_node FOREIGN KEY(node_id) REFERENCES '
                     'learning_node (id) ON DELETE SET NULL, \n'
                     '\tCONSTRAINT fk_memory_candidate_project_id_project FOREIGN KEY(project_id) REFERENCES '
                     'project (id) ON DELETE CASCADE\n'
                     ')',
 'memory_entry': 'CREATE TABLE memory_entry (\n'
                 '\tproject_id VARCHAR(36), \n'
                 '\tuser_id VARCHAR(36), \n'
                 '\tworkspace_id VARCHAR(36), \n'
                 '\tsession_id VARCHAR(36), \n'
                 '\tnode_id VARCHAR(36), \n'
                 '\tlayer VARCHAR NOT NULL, \n'
                 '\tcontent TEXT NOT NULL, \n'
                 '\tsource TEXT NOT NULL, \n'
                 '\torigin JSON NOT NULL, \n'
                 '\tconfidence FLOAT, \n'
                 '\tcandidate_id VARCHAR NOT NULL, \n'
                 '\thistory JSON NOT NULL, \n'
                 '\tdeleted BOOLEAN NOT NULL, \n'
                 '\tstatus VARCHAR NOT NULL, \n'
                 '\tid VARCHAR(36) NOT NULL, \n'
                 '\tcreated_at VARCHAR NOT NULL, \n'
                 '\tupdated_at VARCHAR NOT NULL, \n'
                 '\tCONSTRAINT pk_memory_entry PRIMARY KEY (id), \n'
                 '\tCONSTRAINT ck_memory_entry_layer CHECK (layer IN '
                 "('personal','project','session','learning')), \n"
                 "\tCONSTRAINT ck_memory_entry_status CHECK (status IN ('confirmed','expired')), \n"
                 '\tCONSTRAINT fk_memory_entry_project_id_project FOREIGN KEY(project_id) REFERENCES project '
                 '(id) ON DELETE CASCADE, \n'
                 '\tCONSTRAINT fk_memory_entry_user_id_local_user FOREIGN KEY(user_id) REFERENCES local_user '
                 '(id), \n'
                 '\tCONSTRAINT fk_memory_entry_workspace_id_workspace FOREIGN KEY(workspace_id) REFERENCES '
                 'workspace (id), \n'
                 '\tCONSTRAINT fk_memory_entry_session_id_session FOREIGN KEY(session_id) REFERENCES session '
                 '(id) ON DELETE SET NULL, \n'
                 '\tCONSTRAINT fk_memory_entry_node_id_learning_node FOREIGN KEY(node_id) REFERENCES '
                 'learning_node (id) ON DELETE SET NULL, \n'
                 '\tCONSTRAINT uq_memory_entry_candidate_id UNIQUE (candidate_id)\n'
                 ')',
 'message': 'CREATE TABLE message (\n'
            '\tsession_id VARCHAR(36) NOT NULL, \n'
            '\tlegacy_conversation_id VARCHAR, \n'
            '\tseq INTEGER NOT NULL, \n'
            '\tcontext_snapshot_id VARCHAR(36) NOT NULL, \n'
            '\trequest_id VARCHAR, \n'
            '\trole VARCHAR NOT NULL, \n'
            '\tcontent TEXT NOT NULL, \n'
            '\trun_id VARCHAR, \n'
            '\tid VARCHAR(36) NOT NULL, \n'
            '\tcreated_at VARCHAR NOT NULL, \n'
            '\tupdated_at VARCHAR NOT NULL, \n'
            '\tCONSTRAINT pk_message PRIMARY KEY (id), \n'
            '\tCONSTRAINT uq_message_session_seq UNIQUE (session_id, seq), \n'
            '\tCONSTRAINT uq_message_session_request UNIQUE (session_id, request_id), \n'
            '\tCONSTRAINT ck_message_seq CHECK (seq >= 1), \n'
            "\tCONSTRAINT ck_message_role CHECK (role IN ('user','assistant','system')), \n"
            '\tCONSTRAINT fk_message_session_id_session FOREIGN KEY(session_id) REFERENCES session (id) ON '
            'DELETE CASCADE, \n'
            '\tCONSTRAINT fk_message_context_snapshot_id_context_snapshot FOREIGN KEY(context_snapshot_id) '
            'REFERENCES context_snapshot (id)\n'
            ')',
 'practice': 'CREATE TABLE practice (\n'
             '\tspace_id VARCHAR(36) NOT NULL, \n'
             '\tnode_id VARCHAR(36), \n'
             '\tnode_revision_id VARCHAR(36), \n'
             '\ttitle VARCHAR(200) NOT NULL, \n'
             '\tinstructions TEXT NOT NULL, \n'
             '\ttype VARCHAR NOT NULL, \n'
             '\tdifficulty INTEGER, \n'
             '\tsource VARCHAR NOT NULL, \n'
             '\tsource_run_id VARCHAR(36), \n'
             '\tproject_id VARCHAR(36) NOT NULL, \n'
             '\tid VARCHAR(36) NOT NULL, \n'
             '\tcreated_at VARCHAR NOT NULL, \n'
             '\tupdated_at VARCHAR NOT NULL, \n'
             '\tCONSTRAINT pk_practice PRIMARY KEY (id), \n'
             '\tCONSTRAINT ck_practice_type CHECK (type IN '
             "('coding','quiz','writing','speaking','experiment')), \n"
             '\tCONSTRAINT ck_practice_difficulty CHECK (difficulty IS NULL OR difficulty BETWEEN 1 AND '
             '5), \n'
             '\tCONSTRAINT fk_practice_space_id_space FOREIGN KEY(space_id) REFERENCES space (id) ON DELETE '
             'CASCADE, \n'
             '\tCONSTRAINT fk_practice_node_id_learning_node FOREIGN KEY(node_id) REFERENCES learning_node '
             '(id) ON DELETE SET NULL, \n'
             '\tCONSTRAINT fk_practice_node_revision_id_learning_node_revision FOREIGN KEY(node_revision_id) '
             'REFERENCES learning_node_revision (id) ON DELETE SET NULL, \n'
             '\tCONSTRAINT fk_practice_source_run_id_execution_run FOREIGN KEY(source_run_id) REFERENCES '
             'execution_run (id) ON DELETE SET NULL, \n'
             '\tCONSTRAINT fk_practice_project_id_project FOREIGN KEY(project_id) REFERENCES project (id) ON '
             'DELETE CASCADE\n'
             ')',
 'practice_attempt': 'CREATE TABLE practice_attempt (\n'
                     '\tpractice_id VARCHAR(36) NOT NULL, \n'
                     '\tsession_id VARCHAR(36), \n'
                     '\tcontext_snapshot_id VARCHAR(36), \n'
                     '\tsubmission JSON NOT NULL, \n'
                     '\trun_id VARCHAR(36), \n'
                     '\tstatus VARCHAR NOT NULL, \n'
                     '\tstdout TEXT NOT NULL, \n'
                     '\tstderr TEXT NOT NULL, \n'
                     '\texit_code INTEGER, \n'
                     '\tid VARCHAR(36) NOT NULL, \n'
                     '\tcreated_at VARCHAR NOT NULL, \n'
                     '\tupdated_at VARCHAR NOT NULL, \n'
                     '\tCONSTRAINT pk_practice_attempt PRIMARY KEY (id), \n'
                     '\tCONSTRAINT fk_practice_attempt_practice_id_practice FOREIGN KEY(practice_id) '
                     'REFERENCES practice (id) ON DELETE CASCADE, \n'
                     '\tCONSTRAINT fk_practice_attempt_session_id_session FOREIGN KEY(session_id) REFERENCES '
                     'session (id) ON DELETE SET NULL, \n'
                     '\tCONSTRAINT fk_practice_attempt_context_snapshot_id_context_snapshot FOREIGN '
                     'KEY(context_snapshot_id) REFERENCES context_snapshot (id) ON DELETE SET NULL, \n'
                     '\tCONSTRAINT fk_practice_attempt_run_id_execution_run FOREIGN KEY(run_id) REFERENCES '
                     'execution_run (id) ON DELETE SET NULL\n'
                     ')',
 'practice_coding_config': 'CREATE TABLE practice_coding_config (\n'
                           '\tpractice_id VARCHAR(36) NOT NULL, \n'
                           '\tlanguage VARCHAR NOT NULL, \n'
                           '\trunner VARCHAR NOT NULL, \n'
                           '\tstarter_code TEXT NOT NULL, \n'
                           '\tsolution TEXT NOT NULL, \n'
                           '\ttest_code TEXT NOT NULL, \n'
                           '\tCONSTRAINT pk_practice_coding_config PRIMARY KEY (practice_id), \n'
                           "\tCONSTRAINT ck_practice_coding_config_language CHECK (language='python'), \n"
                           '\tCONSTRAINT ck_practice_coding_config_runner CHECK '
                           "(runner='python-unittest'), \n"
                           '\tCONSTRAINT fk_practice_coding_config_practice_id_practice FOREIGN '
                           'KEY(practice_id) REFERENCES practice (id) ON DELETE CASCADE\n'
                           ')',
 'project': 'CREATE TABLE project (\n'
            '\tworkspace_id VARCHAR(36) NOT NULL, \n'
            '\ttitle VARCHAR(200) NOT NULL, \n'
            '\tdescription TEXT NOT NULL, \n'
            '\tgoal TEXT NOT NULL, \n'
            '\tstage VARCHAR NOT NULL, \n'
            '\tstatus VARCHAR NOT NULL, \n'
            '\tid VARCHAR(36) NOT NULL, \n'
            '\tcreated_at VARCHAR NOT NULL, \n'
            '\tupdated_at VARCHAR NOT NULL, \n'
            '\tCONSTRAINT pk_project PRIMARY KEY (id), \n'
            '\tCONSTRAINT ck_project_stage CHECK (stage IN '
            "('learning','exploration','prototype','work','completed')), \n"
            "\tCONSTRAINT ck_project_status CHECK (status IN ('active','paused','completed')), \n"
            '\tCONSTRAINT fk_project_workspace_id_workspace FOREIGN KEY(workspace_id) REFERENCES workspace '
            '(id)\n'
            ')',
 'prompt_version': 'CREATE TABLE prompt_version (\n'
                   '\tpurpose VARCHAR NOT NULL, \n'
                   '\tversion INTEGER NOT NULL, \n'
                   '\tcontent TEXT NOT NULL, \n'
                   '\tid VARCHAR(36) NOT NULL, \n'
                   '\tcreated_at VARCHAR NOT NULL, \n'
                   '\tupdated_at VARCHAR NOT NULL, \n'
                   '\tCONSTRAINT pk_prompt_version PRIMARY KEY (id), \n'
                   '\tCONSTRAINT uq_prompt_version_purpose UNIQUE (purpose, version)\n'
                   ')',
 'proposal': 'CREATE TABLE proposal (\n'
             '\tspace_id VARCHAR(36) NOT NULL, \n'
             '\tdelivery_space_id VARCHAR(36), \n'
             '\tsession_id VARCHAR(36), \n'
             '\ttitle VARCHAR NOT NULL, \n'
             '\tgoal TEXT NOT NULL, \n'
             '\tbackground TEXT NOT NULL, \n'
             '\thypothesis TEXT NOT NULL, \n'
             '\tmethod TEXT NOT NULL, \n'
             '\trisks TEXT NOT NULL, \n'
             '\tacceptance_criteria TEXT NOT NULL, \n'
             '\tmaterial_id VARCHAR(36), \n'
             '\tstatus VARCHAR NOT NULL, \n'
             '\tversion INTEGER NOT NULL, \n'
             '\tproject_id VARCHAR(36) NOT NULL, \n'
             '\tid VARCHAR(36) NOT NULL, \n'
             '\tcreated_at VARCHAR NOT NULL, \n'
             '\tupdated_at VARCHAR NOT NULL, \n'
             '\tCONSTRAINT pk_proposal PRIMARY KEY (id), \n'
             "\tCONSTRAINT ck_proposal_status CHECK (status IN ('draft','confirmed','rejected')), \n"
             '\tCONSTRAINT fk_proposal_space_id_space FOREIGN KEY(space_id) REFERENCES space (id) ON DELETE '
             'CASCADE, \n'
             '\tCONSTRAINT fk_proposal_delivery_space_id_space FOREIGN KEY(delivery_space_id) REFERENCES '
             'space (id), \n'
             '\tCONSTRAINT fk_proposal_session_id_session FOREIGN KEY(session_id) REFERENCES session (id) ON '
             'DELETE SET NULL, \n'
             '\tCONSTRAINT fk_proposal_material_id_material FOREIGN KEY(material_id) REFERENCES material '
             '(id), \n'
             '\tCONSTRAINT fk_proposal_project_id_project FOREIGN KEY(project_id) REFERENCES project (id) ON '
             'DELETE CASCADE\n'
             ')',
 'provider_config': 'CREATE TABLE provider_config (\n'
                    '\tprovider VARCHAR NOT NULL, \n'
                    '\tmodel VARCHAR NOT NULL, \n'
                    '\tdaily_token_limit INTEGER NOT NULL, \n'
                    '\trun_token_limit INTEGER NOT NULL, \n'
                    '\tmax_output_tokens INTEGER NOT NULL, \n'
                    '\tinput_price FLOAT, \n'
                    '\tcached_price FLOAT, \n'
                    '\toutput_price FLOAT, \n'
                    '\tprice_date VARCHAR, \n'
                    '\tid VARCHAR(36) NOT NULL, \n'
                    '\tcreated_at VARCHAR NOT NULL, \n'
                    '\tupdated_at VARCHAR NOT NULL, \n'
                    '\tCONSTRAINT pk_provider_config PRIMARY KEY (id), \n'
                    '\tCONSTRAINT uq_provider_config_provider UNIQUE (provider)\n'
                    ')',
 'run_event': 'CREATE TABLE run_event (\n'
              '\trun_id VARCHAR(36) NOT NULL, \n'
              '\tseq INTEGER NOT NULL, \n'
              '\ttype VARCHAR NOT NULL, \n'
              '\tpayload JSON NOT NULL, \n'
              '\tid VARCHAR(36) NOT NULL, \n'
              '\tcreated_at VARCHAR NOT NULL, \n'
              '\tupdated_at VARCHAR NOT NULL, \n'
              '\tCONSTRAINT pk_run_event PRIMARY KEY (id), \n'
              '\tCONSTRAINT uq_run_event_run_id UNIQUE (run_id, seq), \n'
              '\tCONSTRAINT fk_run_event_run_id_execution_run FOREIGN KEY(run_id) REFERENCES execution_run '
              '(id) ON DELETE CASCADE\n'
              ')',
 'runtime_state': 'CREATE TABLE runtime_state (\n'
                  '\t"key" VARCHAR NOT NULL, \n'
                  '\tvalue JSON NOT NULL, \n'
                  '\tupdated_at VARCHAR NOT NULL, \n'
                  '\tCONSTRAINT pk_runtime_state PRIMARY KEY ("key")\n'
                  ')',
 'session': 'CREATE TABLE session (\n'
            '\tspace_id VARCHAR(36) NOT NULL, \n'
            '\ttitle VARCHAR(200) NOT NULL, \n'
            '\tstatus VARCHAR NOT NULL, \n'
            '\trevision INTEGER NOT NULL, \n'
            '\tcurrent_focus JSON NOT NULL, \n'
            '\tsummary TEXT, \n'
            '\tproject_id VARCHAR(36) NOT NULL, \n'
            '\tid VARCHAR(36) NOT NULL, \n'
            '\tcreated_at VARCHAR NOT NULL, \n'
            '\tupdated_at VARCHAR NOT NULL, \n'
            '\tCONSTRAINT pk_session PRIMARY KEY (id), \n'
            "\tCONSTRAINT ck_session_status CHECK (status IN ('active','paused','completed')), \n"
            '\tCONSTRAINT ck_session_revision CHECK (revision >= 1), \n'
            '\tCONSTRAINT fk_session_space_id_space FOREIGN KEY(space_id) REFERENCES space (id) ON DELETE '
            'CASCADE, \n'
            '\tCONSTRAINT fk_session_project_id_project FOREIGN KEY(project_id) REFERENCES project (id) ON '
            'DELETE CASCADE\n'
            ')',
 'session_draft': 'CREATE TABLE session_draft (\n'
                  '\tsession_id VARCHAR(36) NOT NULL, \n'
                  '\tkind VARCHAR NOT NULL, \n'
                  '\ttarget_id VARCHAR NOT NULL, \n'
                  '\tcontent TEXT NOT NULL, \n'
                  '\trevision INTEGER NOT NULL, \n'
                  '\tid VARCHAR(36) NOT NULL, \n'
                  '\tcreated_at VARCHAR NOT NULL, \n'
                  '\tupdated_at VARCHAR NOT NULL, \n'
                  '\tCONSTRAINT pk_session_draft PRIMARY KEY (id), \n'
                  '\tCONSTRAINT uq_session_draft_target UNIQUE (session_id, kind, target_id), \n'
                  '\tCONSTRAINT ck_session_draft_kind CHECK (kind IN '
                  "('message_composer','practice_code')), \n"
                  '\tCONSTRAINT ck_session_draft_revision CHECK (revision >= 1), \n'
                  '\tCONSTRAINT fk_session_draft_session_id_session FOREIGN KEY(session_id) REFERENCES '
                  'session (id) ON DELETE CASCADE\n'
                  ')',
 'session_evidence': 'CREATE TABLE session_evidence (\n'
                     '\tsession_id VARCHAR(36) NOT NULL, \n'
                     '\tassessment_id VARCHAR(36) NOT NULL, \n'
                     '\tid VARCHAR(36) NOT NULL, \n'
                     '\tcreated_at VARCHAR NOT NULL, \n'
                     '\tupdated_at VARCHAR NOT NULL, \n'
                     '\tCONSTRAINT pk_session_evidence PRIMARY KEY (id), \n'
                     '\tCONSTRAINT uq_session_evidence_pair UNIQUE (session_id, assessment_id), \n'
                     '\tCONSTRAINT fk_session_evidence_session_id_session FOREIGN KEY(session_id) REFERENCES '
                     'session (id) ON DELETE CASCADE, \n'
                     '\tCONSTRAINT fk_session_evidence_assessment_id_assessment FOREIGN KEY(assessment_id) '
                     'REFERENCES assessment (id) ON DELETE CASCADE\n'
                     ')',
 'space': 'CREATE TABLE space (\n'
          '\tname VARCHAR(200) NOT NULL, \n'
          '\tpreset VARCHAR NOT NULL, \n'
          '\tcapabilities JSON NOT NULL, \n'
          '\tstatus VARCHAR NOT NULL, \n'
          '\trevision INTEGER NOT NULL, \n'
          '\tproject_id VARCHAR(36) NOT NULL, \n'
          '\tid VARCHAR(36) NOT NULL, \n'
          '\tcreated_at VARCHAR NOT NULL, \n'
          '\tupdated_at VARCHAR NOT NULL, \n'
          '\tCONSTRAINT pk_space PRIMARY KEY (id), \n'
          '\tCONSTRAINT uq_space_project_name UNIQUE (project_id, name), \n'
          "\tCONSTRAINT ck_space_status CHECK (status IN ('active','archived')), \n"
          '\tCONSTRAINT ck_space_revision CHECK (revision >= 1), \n'
          '\tCONSTRAINT ck_space_capabilities CHECK (json_valid(capabilities) AND json_type(capabilities) = '
          "'array'), \n"
          '\tCONSTRAINT fk_space_project_id_project FOREIGN KEY(project_id) REFERENCES project (id) ON '
          'DELETE CASCADE\n'
          ')',
 'space_artifact': 'CREATE TABLE space_artifact (\n'
                   '\tspace_id VARCHAR(36) NOT NULL, \n'
                   '\tartifact_id VARCHAR(36) NOT NULL, \n'
                   '\tid VARCHAR(36) NOT NULL, \n'
                   '\tcreated_at VARCHAR NOT NULL, \n'
                   '\tupdated_at VARCHAR NOT NULL, \n'
                   '\tCONSTRAINT pk_space_artifact PRIMARY KEY (id), \n'
                   '\tCONSTRAINT uq_space_artifact_pair UNIQUE (space_id, artifact_id), \n'
                   '\tCONSTRAINT fk_space_artifact_space_id_space FOREIGN KEY(space_id) REFERENCES space '
                   '(id) ON DELETE CASCADE, \n'
                   '\tCONSTRAINT fk_space_artifact_artifact_id_artifact FOREIGN KEY(artifact_id) REFERENCES '
                   'artifact (id) ON DELETE CASCADE\n'
                   ')',
 'space_material': 'CREATE TABLE space_material (\n'
                   '\tspace_id VARCHAR(36) NOT NULL, \n'
                   '\tmaterial_id VARCHAR(36) NOT NULL, \n'
                   '\tid VARCHAR(36) NOT NULL, \n'
                   '\tcreated_at VARCHAR NOT NULL, \n'
                   '\tupdated_at VARCHAR NOT NULL, \n'
                   '\tCONSTRAINT pk_space_material PRIMARY KEY (id), \n'
                   '\tCONSTRAINT uq_space_material_pair UNIQUE (space_id, material_id), \n'
                   '\tCONSTRAINT fk_space_material_space_id_space FOREIGN KEY(space_id) REFERENCES space '
                   '(id) ON DELETE CASCADE, \n'
                   '\tCONSTRAINT fk_space_material_material_id_material FOREIGN KEY(material_id) REFERENCES '
                   'material (id) ON DELETE CASCADE\n'
                   ')',
 'task': 'CREATE TABLE task (\n'
         '\tspace_id VARCHAR(36) NOT NULL, \n'
         '\tsession_id VARCHAR(36), \n'
         '\tproposal_id VARCHAR(36) NOT NULL, \n'
         '\ttitle VARCHAR NOT NULL, \n'
         '\tinstructions TEXT NOT NULL, \n'
         '\tacceptance_criteria TEXT NOT NULL, \n'
         '\tstatus VARCHAR NOT NULL, \n'
         '\tproject_id VARCHAR(36) NOT NULL, \n'
         '\tid VARCHAR(36) NOT NULL, \n'
         '\tcreated_at VARCHAR NOT NULL, \n'
         '\tupdated_at VARCHAR NOT NULL, \n'
         '\tCONSTRAINT pk_task PRIMARY KEY (id), \n'
         '\tCONSTRAINT ck_task_status CHECK (status IN '
         "('planned','running','waiting_review','completed')), \n"
         '\tCONSTRAINT fk_task_space_id_space FOREIGN KEY(space_id) REFERENCES space (id) ON DELETE '
         'CASCADE, \n'
         '\tCONSTRAINT fk_task_session_id_session FOREIGN KEY(session_id) REFERENCES session (id) ON DELETE '
         'SET NULL, \n'
         '\tCONSTRAINT uq_task_proposal_id UNIQUE (proposal_id), \n'
         '\tCONSTRAINT fk_task_proposal_id_proposal FOREIGN KEY(proposal_id) REFERENCES proposal (id), \n'
         '\tCONSTRAINT fk_task_project_id_project FOREIGN KEY(project_id) REFERENCES project (id) ON DELETE '
         'CASCADE\n'
         ')',
 'usage_record': 'CREATE TABLE usage_record (\n'
                 '\trequest_id VARCHAR NOT NULL, \n'
                 '\tproject_id VARCHAR NOT NULL, \n'
                 '\trun_id VARCHAR NOT NULL, \n'
                 '\tpurpose VARCHAR NOT NULL, \n'
                 '\tmodel VARCHAR NOT NULL, \n'
                 '\tstatus VARCHAR NOT NULL, \n'
                 '\tinput_tokens INTEGER NOT NULL, \n'
                 '\tcached_tokens INTEGER NOT NULL, \n'
                 '\toutput_tokens INTEGER NOT NULL, \n'
                 '\treserved_tokens INTEGER NOT NULL, \n'
                 '\tcost FLOAT, \n'
                 '\tprice_date VARCHAR, \n'
                 '\tprice_snapshot JSON NOT NULL, \n'
                 '\trequest_payload JSON NOT NULL, \n'
                 '\tresponse_payload JSON NOT NULL, \n'
                 '\tprompt_version_id VARCHAR, \n'
                 '\tid VARCHAR(36) NOT NULL, \n'
                 '\tcreated_at VARCHAR NOT NULL, \n'
                 '\tupdated_at VARCHAR NOT NULL, \n'
                 '\tCONSTRAINT pk_usage_record PRIMARY KEY (id), \n'
                 '\tCONSTRAINT uq_usage_record_request_id UNIQUE (request_id)\n'
                 ')',
 'workspace': 'CREATE TABLE workspace (\n'
              '\towner_user_id VARCHAR(36) NOT NULL, \n'
              '\tname VARCHAR(200) NOT NULL, \n'
              '\tid VARCHAR(36) NOT NULL, \n'
              '\tcreated_at VARCHAR NOT NULL, \n'
              '\tupdated_at VARCHAR NOT NULL, \n'
              '\tCONSTRAINT pk_workspace PRIMARY KEY (id), \n'
              '\tCONSTRAINT fk_workspace_owner_user_id_local_user FOREIGN KEY(owner_user_id) REFERENCES '
              'local_user (id)\n'
              ')'}

INDEX_SQL = {'agent_definition': (),
 'annotation': ('CREATE INDEX ix_annotation_material_id ON annotation (material_id)',),
 'approval': ('CREATE INDEX ix_approval_run_id ON approval (run_id)',),
 'artifact': ('CREATE INDEX ix_artifact_project_id ON artifact (project_id)',
              'CREATE INDEX ix_artifact_source_run_id ON artifact (source_run_id)',
              'CREATE INDEX ix_artifact_task_id ON artifact (task_id)'),
 'artifact_version': ('CREATE INDEX ix_artifact_version_artifact_id ON artifact_version (artifact_id)',),
 'assessment': ('CREATE INDEX ix_assessment_node_id ON assessment (node_id)',
                'CREATE INDEX ix_assessment_project_id ON assessment (project_id)'),
 'budget': (),
 'context_snapshot': ('CREATE INDEX ix_context_snapshot_project_id ON context_snapshot (project_id)',
                      'CREATE INDEX ix_context_snapshot_session_id ON context_snapshot (session_id)',
                      'CREATE INDEX ix_context_snapshot_space_id ON context_snapshot (space_id)'),
 'domain_import_map': ('CREATE INDEX ix_domain_import_map_project_id ON domain_import_map (project_id)',),
 'execution_run': ('CREATE INDEX ix_execution_run_project_id ON execution_run (project_id)',
                   'CREATE INDEX ix_execution_run_session_id ON execution_run (session_id)',
                   'CREATE INDEX ix_execution_run_status ON execution_run (status)',
                   'CREATE UNIQUE INDEX uq_active_project_writer ON execution_run (project_id) WHERE kind = '
                   "'coding' AND permission_level = 1 AND status IN ('queued', 'running', "
                   "'awaiting_approval', 'awaiting_review')",
                   'CREATE UNIQUE INDEX uq_active_session_chat ON execution_run (session_id) WHERE kind = '
                   "'chat' AND session_id IS NOT NULL AND status IN ('queued', 'running', "
                   "'awaiting_approval')"),
 'graph_edge': ('CREATE INDEX ix_graph_edge_graph_version_id ON graph_edge (graph_version_id)',),
 'graph_version_node': ('CREATE INDEX ix_graph_version_node_graph_version_id ON graph_version_node '
                        '(graph_version_id)',
                        'CREATE INDEX ix_graph_version_node_node_id ON graph_version_node (node_id)'),
 'learning_graph': (),
 'learning_graph_version': ('CREATE INDEX ix_learning_graph_version_graph_id ON learning_graph_version '
                            '(graph_id)',),
 'learning_node': ('CREATE INDEX ix_learning_node_graph_id ON learning_node (graph_id)',
                   'CREATE INDEX ix_learning_node_project_id ON learning_node (project_id)'),
 'learning_node_revision': ('CREATE INDEX ix_learning_node_revision_node_id ON learning_node_revision '
                            '(node_id)',),
 'local_user': (),
 'mastery_proposal': ('CREATE INDEX ix_mastery_proposal_assessment_id ON mastery_proposal (assessment_id)',
                      'CREATE INDEX ix_mastery_proposal_node_id ON mastery_proposal (node_id)'),
 'mastery_state': ('CREATE INDEX ix_mastery_state_node_id ON mastery_state (node_id)',
                   'CREATE INDEX ix_mastery_state_project_id ON mastery_state (project_id)',
                   'CREATE INDEX ix_mastery_state_user_id ON mastery_state (user_id)'),
 'material': ('CREATE INDEX ix_material_project_id ON material (project_id)',),
 'memory_candidate': ('CREATE INDEX ix_memory_candidate_project_id ON memory_candidate (project_id)',),
 'memory_entry': ('CREATE INDEX ix_memory_entry_project_id ON memory_entry (project_id)',),
 'message': ('CREATE INDEX ix_message_context_snapshot_id ON message (context_snapshot_id)',
             'CREATE INDEX ix_message_session_id ON message (session_id)'),
 'practice': ('CREATE INDEX ix_practice_node_id ON practice (node_id)',
              'CREATE INDEX ix_practice_project_id ON practice (project_id)',
              'CREATE INDEX ix_practice_space_id ON practice (space_id)'),
 'practice_attempt': ('CREATE INDEX ix_practice_attempt_practice_id ON practice_attempt (practice_id)',),
 'practice_coding_config': (),
 'project': ('CREATE INDEX ix_project_workspace_id ON project (workspace_id)',),
 'prompt_version': (),
 'proposal': ('CREATE INDEX ix_proposal_project_id ON proposal (project_id)',
              'CREATE INDEX ix_proposal_space_id ON proposal (space_id)'),
 'provider_config': (),
 'run_event': ('CREATE INDEX ix_run_event_run_id ON run_event (run_id)',),
 'runtime_state': (),
 'session': ('CREATE INDEX ix_session_project_id ON session (project_id)',
             'CREATE INDEX ix_session_space_id ON session (space_id)'),
 'session_draft': ('CREATE INDEX ix_session_draft_session_id ON session_draft (session_id)',),
 'session_evidence': ('CREATE INDEX ix_session_evidence_assessment_id ON session_evidence (assessment_id)',
                      'CREATE INDEX ix_session_evidence_session_id ON session_evidence (session_id)'),
 'space': ('CREATE INDEX ix_space_project_id ON space (project_id)',),
 'space_artifact': ('CREATE INDEX ix_space_artifact_artifact_id ON space_artifact (artifact_id)',
                    'CREATE INDEX ix_space_artifact_space_id ON space_artifact (space_id)'),
 'space_material': ('CREATE INDEX ix_space_material_material_id ON space_material (material_id)',
                    'CREATE INDEX ix_space_material_space_id ON space_material (space_id)'),
 'task': ('CREATE INDEX ix_task_project_id ON task (project_id)',
          'CREATE INDEX ix_task_space_id ON task (space_id)'),
 'usage_record': ('CREATE INDEX ix_usage_record_project_id ON usage_record (project_id)',
                  'CREATE INDEX ix_usage_record_run_id ON usage_record (run_id)'),
 'workspace': ('CREATE INDEX ix_workspace_owner_user_id ON workspace (owner_user_id)',)}

