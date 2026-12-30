use super::*;
use pretty_assertions::assert_eq;
use serde_json::Value;

const EXAMPLE: &str = include_str!(concat!(
    env!("CARGO_MANIFEST_DIR"),
    "/../../../plugin-ip-lab/example-input.json"
));

#[tokio::test]
async fn simulation_matches_the_reference_result() {
    let output = run("run_simulation", EXAMPLE).await.expect("python runs");

    assert_eq!((output.exit_code, output.stderr.as_str()), (Some(0), ""));
    let result: Value = serde_json::from_str(&output.stdout).expect("JSON result");
    assert_eq!(result["peak_temperature_c"], 91.57);
    assert_eq!(result["interface_jumps_k"][0]["jump"], 7.77);
    // Derived from a private string in the solver, so this shows the obfuscated logic is intact.
    assert_eq!(result["run_id"], "61bf0959f3e7");
}

#[tokio::test]
async fn invalid_input_reports_the_script_error() {
    let output = run("run_simulation", "{}").await.expect("python runs");

    assert_eq!(output.exit_code, Some(2));
    assert!(output.stderr.contains("input is missing: layers"));
}
