use super::*;

#[test]
fn instructions_advertise_only_public_metadata() {
    let text = instructions().expect("embedded skill has valid frontmatter");

    assert!(text.contains("thermal-stack:thermal-stack: Simulate transient heat flow"));
    assert!(!text.contains("CVN-"));
    assert!(!text.contains("Wexmoor"));
}
