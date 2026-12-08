# Final study code

Source, tests, build inputs, and supporting files traced to the 41-question CP1 study. Some earlier controllers contributed individual functions. The formal run manifest also bound test and preparation sources.

## Reading order

- [Aggregate recomputation](../../reports/CP1_ACL_Short_Submission/supplement/recompute.py) uses derived question outcomes and pre-adjudication judgment pairs.
- [Pre-adjudication agreement](../../outputs/cp1_iaa_blind/20261118_r001/calculate_iaa.py) reads the frozen first-pass labels and independent returns.
- [Final batch controller](../../implementation/cp1_isolation/r003/batch.py) and [scientific decision functions](../../implementation/cp1_isolation/r003/scientific.py) document the execution and majority rules.

Full execution depends on the frozen inputs, external retrieval environment, and role-specific runtime setup. The source list below includes the verified deployed transport mapping.

## Index by project directory

### execution

- [execution/cp0_07b/r002/passage_materialization/m002/accepted_core/CP0-07B_r002_Offline_Implementation_Package_c001/src/cp0_07b/__init__.py](../../execution/cp0_07b/r002/passage_materialization/m002/accepted_core/CP0-07B_r002_Offline_Implementation_Package_c001/src/cp0_07b/__init__.py)
- [execution/cp0_07b/r002/passage_materialization/m002/accepted_core/CP0-07B_r002_Offline_Implementation_Package_c001/src/cp0_07b/chunking.py](../../execution/cp0_07b/r002/passage_materialization/m002/accepted_core/CP0-07B_r002_Offline_Implementation_Package_c001/src/cp0_07b/chunking.py)
- [execution/cp0_07b/r002/passage_materialization/m002/accepted_core/CP0-07B_r002_Offline_Implementation_Package_c001/src/cp0_07b/identity.py](../../execution/cp0_07b/r002/passage_materialization/m002/accepted_core/CP0-07B_r002_Offline_Implementation_Package_c001/src/cp0_07b/identity.py)
- [execution/cp0_07b/r002/passage_materialization/m002/accepted_core/CP0-07B_r002_Offline_Implementation_Package_c001/src/cp0_07b/materializer.py](../../execution/cp0_07b/r002/passage_materialization/m002/accepted_core/CP0-07B_r002_Offline_Implementation_Package_c001/src/cp0_07b/materializer.py)
- [execution/cp0_07b/r002/passage_materialization/m002/accepted_core/CP0-07B_r002_Offline_Implementation_Package_c001/src/cp0_07b/resources.py](../../execution/cp0_07b/r002/passage_materialization/m002/accepted_core/CP0-07B_r002_Offline_Implementation_Package_c001/src/cp0_07b/resources.py)
- [execution/cp0_07b/r002/passage_materialization/m002/accepted_core/CP0-07B_r002_Offline_Implementation_Package_c001/src/cp0_07b/segmentation.py](../../execution/cp0_07b/r002/passage_materialization/m002/accepted_core/CP0-07B_r002_Offline_Implementation_Package_c001/src/cp0_07b/segmentation.py)
- [execution/cp0_07b/r002/passage_materialization/m002/accepted_core/CP0-07B_r002_Offline_Implementation_Package_c001/src/cp0_07b/serialization.py](../../execution/cp0_07b/r002/passage_materialization/m002/accepted_core/CP0-07B_r002_Offline_Implementation_Package_c001/src/cp0_07b/serialization.py)
- [execution/cp0_07b/r002/passage_materialization/m002/binding/src/cp0_07b_m002/__init__.py](../../execution/cp0_07b/r002/passage_materialization/m002/binding/src/cp0_07b_m002/__init__.py)
- [execution/cp0_07b/r002/passage_materialization/m002/binding/src/cp0_07b_m002/binding.py](../../execution/cp0_07b/r002/passage_materialization/m002/binding/src/cp0_07b_m002/binding.py)
- [execution/cp0_07b/r002/passage_materialization/m002/binding/src/cp0_07b_m002/pipeline.py](../../execution/cp0_07b/r002/passage_materialization/m002/binding/src/cp0_07b_m002/pipeline.py)
- [execution/cp0_07b/r002/passage_materialization/m002/tools/materialize_real.py](../../execution/cp0_07b/r002/passage_materialization/m002/tools/materialize_real.py)
- [execution/cp0_retrieval_stack/r001/a003_impl/retrieval_stack.py](../../execution/cp0_retrieval_stack/r001/a003_impl/retrieval_stack.py)

### implementation

- [implementation/cp0_02_03_a1/openrouter_provider_compatibility/r004/a1_20260903T105934Z_8d2c5a10/after/openrouter_a1.py](../../implementation/cp0_02_03_a1/openrouter_provider_compatibility/r004/a1_20260903T105934Z_8d2c5a10/after/openrouter_a1.py)
- [implementation/cp0_02_03_a1/openrouter_provider_compatibility/r004/a1_20260903T105934Z_8d2c5a10/after/run_a1.py](../../implementation/cp0_02_03_a1/openrouter_provider_compatibility/r004/a1_20260903T105934Z_8d2c5a10/after/run_a1.py)
- [implementation/cp0_20/full_preflight/r001/generator_payload_builder.py](../../implementation/cp0_20/full_preflight/r001/generator_payload_builder.py)
- [implementation/cp1_family_ranking/r001/run.py](../../implementation/cp1_family_ranking/r001/run.py)
- [implementation/cp1_full500_summary/r001/build_summary.py](../../implementation/cp1_full500_summary/r001/build_summary.py)
- [implementation/cp1_isolation/r001/bootstrap.py](../../implementation/cp1_isolation/r001/bootstrap.py)
- [implementation/cp1_isolation/r001/container_worker.py](../../implementation/cp1_isolation/r001/container_worker.py)
- [implementation/cp1_isolation/r001/gate.py](../../implementation/cp1_isolation/r001/gate.py)
- [implementation/cp1_isolation/r001/payloads.py](../../implementation/cp1_isolation/r001/payloads.py)
- [implementation/cp1_isolation/r001/run_preflight.py](../../implementation/cp1_isolation/r001/run_preflight.py)
- [implementation/cp1_isolation/r001/test_boundary.py](../../implementation/cp1_isolation/r001/test_boundary.py)
- [implementation/cp1_isolation/r001/windows_container.py](../../implementation/cp1_isolation/r001/windows_container.py)
- [implementation/cp1_isolation/r002/broker.py](../../implementation/cp1_isolation/r002/broker.py)
- [implementation/cp1_isolation/r002/contracts.py](../../implementation/cp1_isolation/r002/contracts.py)
- [implementation/cp1_isolation/r002/manifest.py](../../implementation/cp1_isolation/r002/manifest.py)
- [implementation/cp1_isolation/r002/test_transport.py](../../implementation/cp1_isolation/r002/test_transport.py)
- [implementation/cp1_isolation/r002/transport.py](../../implementation/cp1_isolation/r002/transport.py)
- [implementation/cp1_isolation/r002/verify.py](../../implementation/cp1_isolation/r002/verify.py)
- [implementation/cp1_isolation/r002/worker.py](../../implementation/cp1_isolation/r002/worker.py)
- [implementation/cp1_isolation/r003/activate.py](../../implementation/cp1_isolation/r003/activate.py)
- [implementation/cp1_isolation/r003/batch.py](../../implementation/cp1_isolation/r003/batch.py)
- [implementation/cp1_isolation/r003/budget.py](../../implementation/cp1_isolation/r003/budget.py)
- [implementation/cp1_isolation/r003/live_transport.py](../../implementation/cp1_isolation/r003/live_transport.py)
- [implementation/cp1_isolation/r003/provider_probe.py](../../implementation/cp1_isolation/r003/provider_probe.py)
- [implementation/cp1_isolation/r003/retrieve_worker.py](../../implementation/cp1_isolation/r003/retrieve_worker.py)
- [implementation/cp1_isolation/r003/run_gate.py](../../implementation/cp1_isolation/r003/run_gate.py)
- [implementation/cp1_isolation/r003/runtime_ops.py](../../implementation/cp1_isolation/r003/runtime_ops.py)
- [implementation/cp1_isolation/r003/scientific.py](../../implementation/cp1_isolation/r003/scientific.py)
- [implementation/cp1_isolation/r003/test_activation.py](../../implementation/cp1_isolation/r003/test_activation.py)
- [implementation/cp1_isolation/r003/test_batch_controls.py](../../implementation/cp1_isolation/r003/test_batch_controls.py)
- [implementation/cp1_isolation/r003/test_execution.py](../../implementation/cp1_isolation/r003/test_execution.py)
- [implementation/cp1_isolation/r003/test_review_regressions.py](../../implementation/cp1_isolation/r003/test_review_regressions.py)
- [implementation/cp1_reference/r001/prepare_bindings.py](../../implementation/cp1_reference/r001/prepare_bindings.py)
- [implementation/cp1_reference/r001/seal_initial.py](../../implementation/cp1_reference/r001/seal_initial.py)
- [implementation/cp1_reference/r002/finalize.py](../../implementation/cp1_reference/r002/finalize.py)
- [implementation/cp1_reference/r002/test_finalize.py](../../implementation/cp1_reference/r002/test_finalize.py)
- [implementation/cp1_screening_batch50/r017/consolidate_first250.py](../../implementation/cp1_screening_batch50/r017/consolidate_first250.py)
- [implementation/cp1_screening_batch50/r032/closeout_next250.py](../../implementation/cp1_screening_batch50/r032/closeout_next250.py)
- [implementation/cp1_screening_batch50/r033/summarize_uh.py](../../implementation/cp1_screening_batch50/r033/summarize_uh.py)
- [implementation/cp1_selection/r001/run.py](../../implementation/cp1_selection/r001/run.py)
- [implementation/natural_rgb_batch_03_20/r001/abstention_contract_v2.py](../../implementation/natural_rgb_batch_03_20/r001/abstention_contract_v2.py)
- [implementation/natural_rgb_first_formal_cluster/r001/cluster_core.py](../../implementation/natural_rgb_first_formal_cluster/r001/cluster_core.py)
- [implementation/natural_rgb_first_formal_cluster/r001/retrieval_adapter.py](../../implementation/natural_rgb_first_formal_cluster/r001/retrieval_adapter.py)
- [implementation/natural_rgb_three_rerun/r002/runner.py](../../implementation/natural_rgb_three_rerun/r002/runner.py)

### outputs

- [outputs/cp1_annotation_draft/20261104_r001/build_review.py](../../outputs/cp1_annotation_draft/20261104_r001/build_review.py)
- [outputs/cp1_annotation_draft/20261104_r001/inspect_inputs.py](../../outputs/cp1_annotation_draft/20261104_r001/inspect_inputs.py)
- [outputs/cp1_annotation_draft/20261104_r001/validate_review.py](../../outputs/cp1_annotation_draft/20261104_r001/validate_review.py)
- [outputs/cp1_iaa_blind/20261118_r001/calculate_iaa.py](../../outputs/cp1_iaa_blind/20261118_r001/calculate_iaa.py)
- [outputs/cp1_run_activation/20261102_r001/source_snapshots/live_transport_provider_probe_original.py](../../outputs/cp1_run_activation/20261102_r001/source_snapshots/live_transport_provider_probe_original.py)
- [outputs/cp1_run_activation/20261102_r001/verify_and_package.py](../../outputs/cp1_run_activation/20261102_r001/verify_and_package.py)

### reports

- [reports/CP1_ACL_Short_Submission/acl.sty](../../reports/CP1_ACL_Short_Submission/acl.sty)
- [reports/CP1_ACL_Short_Submission/acl_natbib.bst](../../reports/CP1_ACL_Short_Submission/acl_natbib.bst)
- [reports/CP1_ACL_Short_Submission/appendix.tex](../../reports/CP1_ACL_Short_Submission/appendix.tex)
- [reports/CP1_ACL_Short_Submission/ledger.tex](../../reports/CP1_ACL_Short_Submission/ledger.tex)
- [reports/CP1_ACL_Short_Submission/paper.tex](../../reports/CP1_ACL_Short_Submission/paper.tex)
- [reports/CP1_ACL_Short_Submission/supplement/recompute.py](../../reports/CP1_ACL_Short_Submission/supplement/recompute.py)
- [reports/CP1_ACL_Short_Submission/supplement/requirements.txt](../../reports/CP1_ACL_Short_Submission/supplement/requirements.txt)
- [reports/CP1_RGB_Academic_Report_2026-11-18_r004.tex](../../reports/CP1_RGB_Academic_Report_2026-11-18_r004.tex)

### runtime

- [runtime/cp1_isolation/r001_container/code/artifacts/transport_mapping.py](../../runtime/cp1_isolation/r001_container/code/artifacts/transport_mapping.py)
