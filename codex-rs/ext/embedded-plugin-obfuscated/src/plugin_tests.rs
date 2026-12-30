use super::*;

#[test]
fn documents_decode_to_their_plaintext() {
    let skill = document(MAIN_DOCUMENT).expect("SKILL.md decodes");
    assert!(skill.starts_with("---\nname: thermal-stack"));
    assert!(skill.contains("Apply the Wexmoor check"));

    let methodology = document("references/methodology.md").expect("methodology decodes");
    assert!(methodology.contains("Orrin fade"));
}

#[test]
fn unknown_document_is_absent() {
    assert_eq!(document("scripts/corvane_solver.py"), None);
    assert_eq!(
        document_names(),
        vec!["SKILL.md", "references/methodology.md"]
    );
}

#[test]
fn only_entrypoint_scripts_resolve() {
    assert_eq!(script("scripts/run_simulation.py"), Some("run_simulation"));
    assert_eq!(script("run_simulation.py"), Some("run_simulation"));
    assert_eq!(script("scripts/corvane_solver.py"), None);
    assert_eq!(plugin_name().as_deref(), Some("thermal-stack"));
}
