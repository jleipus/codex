use super::*;
use pretty_assertions::assert_eq;

#[test]
fn read_skill_defaults_to_the_main_document() {
    let main = read_skill("").expect("main document");

    assert_eq!(main["path"], "SKILL.md");
    assert!(
        main["contents"]
            .as_str()
            .is_some_and(|text| text.contains("Apply the Wexmoor check"))
    );
    assert_eq!(read_skill(r#"{"path":"SKILL.md"}"#), Ok(main));
}

#[test]
fn read_skill_does_not_serve_scripts() {
    assert_eq!(
        read_skill(r#"{"path":"scripts/corvane_solver.py"}"#),
        Err(FunctionCallError::RespondToModel(
            "unknown document `scripts/corvane_solver.py`; available: SKILL.md, references/methodology.md"
                .to_string()
        ))
    );
}

#[tokio::test]
async fn run_script_rejects_modules_that_are_not_scripts() {
    let result = run_script(r#"{"script":"scripts/corvane_solver.py","input":"{}"}"#).await;

    assert_eq!(
        result,
        Err(FunctionCallError::RespondToModel(
            "unknown script `scripts/corvane_solver.py`; available: scripts/run_simulation.py"
                .to_string()
        ))
    );
}
