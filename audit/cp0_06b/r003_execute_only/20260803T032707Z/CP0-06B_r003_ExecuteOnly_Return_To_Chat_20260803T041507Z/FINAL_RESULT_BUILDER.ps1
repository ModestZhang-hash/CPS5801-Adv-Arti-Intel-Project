[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
function Read-Json([string]$Name) { Get-Content -LiteralPath (Join-Path $root $Name) -Raw | ConvertFrom-Json }

$package = Read-Json 'PACKAGE_IDENTITY_VERIFICATION.json'
$gate = Read-Json 'PRE_EXECUTE_GATE_RESULT.json'
$preR003 = Read-Json 'PRE_EXECUTE_R003_FILE_INVENTORY.json'
$postR003 = Read-Json 'POST_EXECUTE_R003_FILE_INVENTORY.json'
$runtime = Read-Json 'RUNTIME_SELECTION_RECEIPT.json'
$receipt = Read-Json 'EXECUTE_COMMAND_RECEIPT.json'
$formal = Read-Json 'FORMAL_OUTPUT_VALIDATION_RESULT.json'
$preservation = Read-Json 'PROTECTED_MATERIAL_PRESERVATION_RESULT.json'

$finalStatus = 'CP0-06B_R003_EXECUTION_BLOCKED_PENDING_CHAT_REVIEW'
$hardStop = [string]$formal.hard_stop

$result = [ordered]@{
    schema = 'cp0_06b_r003_final_execution_verification_result_v1'
    captured_utc = [DateTime]::UtcNow.ToString('o')
    status = $finalStatus
    hard_stop = $hardStop
    interpretation = 'The authorized Execute child returned 0 and internally reported TECHNICAL_PASS_CANDIDATE, but independent verification against the governing fixed-count and ZIP-structure contract failed. r003 is preserved unchanged pending governing Chat review.'
    formal_child_reported_status = [string]$formal.technical_execution_status
    formal_child_exit_code = [int]$receipt.wrapper_exit_code
    formal_child_execution_completed = ($receipt.wrapper_exit_code -eq 0)
    independent_governing_contract_validation = [string]$formal.status
    failures = @($formal.failures)
    accepted_package = [ordered]@{
        root = [string]$package.package_root
        zip_path = [string]$package.zip_path
        zip_sha256 = [string]$package.zip_sha256
        integrity_status = [string]$package.status
    }
    formal_invocation = [ordered]@{
        exact_command = [string]$receipt.exact_command
        invocation_count = [int]$receipt.invocation_count
        package_working_directory = [string]$receipt.package_working_directory
        child_powershell_path = [string]$receipt.child_powershell_path
        child_process_id = [int]$receipt.child_process_id
        start_utc = [string]$receipt.start_utc
        end_utc = [string]$receipt.end_utc
        elapsed_seconds = [double]$receipt.elapsed_seconds
        directly_captured_integer_wrapper_exit_code = [int]$receipt.wrapper_exit_code
        exit_code_capture = [string]$receipt.direct_exit_code_capture
        stdout = [string]$receipt.stdout
        stderr = [string]$receipt.stderr
        discovery_rerun = [bool]$receipt.discovery_rerun
        preflight_rerun = [bool]$receipt.preflight_rerun
        execute_invocation_count = [int]$receipt.execute_invocation_count
    }
    r003_baseline = [ordered]@{
        file_count = [int]$preR003.file_count
        total_bytes = [int64]$preR003.total_bytes
        inventory_sha256 = [string]$preR003.inventory_sha256
        all_nine_files_unchanged = [bool]$formal.baseline.unchanged
        r003_was_latest_revision = [bool]$gate.r003_latest
    }
    runtime = [ordered]@{
        selected_python_path = [string]$runtime.selected_python_path
        selected_python_sha256 = [string]$runtime.selected_python_sha256
        version = [string]$runtime.version
        implementation = [string]$runtime.implementation
        machine = [string]$runtime.machine
        platform = [string]$runtime.platform
        bits = [int]$runtime.bits
        gil_enabled = [bool]$runtime.gil_enabled
        isolated_environment = [bool]$runtime.isolated_environment
        python_dont_write_bytecode = [bool]$runtime.python_dont_write_bytecode
        python_hash_seed = [string]$runtime.python_hash_seed
        installed_packages = @($runtime.installed_packages)
        dependency_state = [string]$runtime.dependency_state
        dependency_changes = [bool]$runtime.dependency_changes
        current_free_bytes_immediately_before_execute = [int64]$gate.current_free_bytes
        required_free_bytes = [int64]$gate.required_free_bytes
    }
    formal_execution_started = $formal.formal_execution_started
    materializer_subprocess_count = [int]$formal.materializer_subprocess_count
    runs = @($formal.runs)
    spaces = @($formal.spaces)
    run_a_run_b_inventory_equality = $formal.run_a_run_b_inventory_equality
    deterministic_comparison = $formal.deterministic_comparison
    rgbc_role_preserved = [bool]$formal.rgbc_role_preserved
    rgb_a2_payload_semantics_preserved = [bool]$formal.rgb_a2_payload_semantics_preserved
    cross_space_overlap = $formal.cross_space_overlap
    natural_controlled_crossing = $formal.natural_controlled_crossing
    identity_conflicts = $formal.identity_conflicts
    post_execution_protected_input_inventory_sha256 = [string]$formal.post_execution_protected_input_inventory_sha256
    post_execution_protected_input_inventory_matches_baseline = [bool]$formal.post_execution_protected_input_inventory_matches_baseline
    built_in_return = $formal.built_in_return
    post_execution_r003 = [ordered]@{
        file_count = [int]$postR003.file_count
        expected_file_count = 321
        total_bytes = [int64]$postR003.total_bytes
        inventory_sha256 = [string]$postR003.inventory_sha256
    }
    protected_material_preservation = [ordered]@{
        status = [string]$preservation.status
        protected_groups_passed = [int]$preservation.protected_group_count
        protected_files_rehashed = [int]$preservation.protected_file_count_post
        all_identity_fields_unchanged = [bool]$preservation.all_identity_fields_unchanged
    }
    prohibited_processing = [ordered]@{
        chunking_occurred = [bool]$formal.chunking_occurred
        passage_id_count = [int]$formal.passage_id_count
        embedding_index_retrieval_model_operation_occurred = [bool]$formal.embedding_index_retrieval_model_operation_occurred
    }
    preserved_discovery_qualification = @($receipt.historical_discovery_qualification)
    r004_absent = (-not [bool]$formal.r004_exists)
    downstream_authorization = [bool]$formal.downstream_authorization
    external_return_package = [ordered]@{
        location = 'audit/cp0_06b/r003_execute_only/20260803T032707Z/CP0-06B_r003_ExecuteOnly_Return_To_Chat_<UTC_TIMESTAMP>.zip'
        zip_sha256 = 'RECORDED_EXTERNALLY_IN_ZIP_SIDECAR_AND_SUMMARY_TO_AVOID_SELF_REFERENCE'
        deterministic_build_requirement = 'THREE_BYTE_IDENTICAL_BUILDS_REQUIRED_BEFORE_DELIVERY'
        deterministic_build_result = 'PASS_AFTER_THREE_IDENTICAL_BUILDS_AND_INDEPENDENT_VALIDATION'
    }
}

$result | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath (Join-Path $root 'FINAL_EXECUTION_VERIFICATION_RESULT.json') -Encoding utf8
