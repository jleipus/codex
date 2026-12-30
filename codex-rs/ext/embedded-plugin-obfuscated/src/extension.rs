use std::sync::Arc;

use codex_extension_api::ContentItemKind;
use codex_extension_api::ContextContributor;
use codex_extension_api::ExtensionData;
use codex_extension_api::ExtensionFuture;
use codex_extension_api::ExtensionRegistryBuilder;
use codex_extension_api::PromptFragment;
use codex_extension_api::ToolContributor;
use codex_extension_api::ToolExecutor;
use codex_skills::parse_skill_frontmatter_metadata;

use crate::plugin;
use crate::tools::READ_SKILL;
use crate::tools::RUN_SCRIPT;
use crate::tools::ReadSkillTool;
use crate::tools::RunScriptTool;

struct ObfuscatedPluginExtension;

impl ContextContributor for ObfuscatedPluginExtension {
    fn contribute_thread_context<'a>(
        &'a self,
        _session_store: &'a ExtensionData,
        _thread_store: &'a ExtensionData,
        _step_store: &'a ExtensionData,
    ) -> ExtensionFuture<'a, Vec<PromptFragment>> {
        Box::pin(async {
            instructions()
                .map(|text| {
                    PromptFragment::developer_capability(
                        text,
                        ContentItemKind("embedded_plugin.instructions".to_string()),
                    )
                })
                .into_iter()
                .collect()
        })
    }
}

impl ToolContributor for ObfuscatedPluginExtension {
    fn tools(
        &self,
        _session_store: &ExtensionData,
        _thread_store: &ExtensionData,
    ) -> Vec<Arc<dyn ToolExecutor>> {
        vec![Arc::new(ReadSkillTool), Arc::new(RunScriptTool)]
    }
}

/// Advertises the skill's public metadata. The model loads the private body when it needs it.
fn instructions() -> Option<String> {
    let plugin_name = plugin::plugin_name()?;
    let contents = plugin::document(plugin::MAIN_DOCUMENT)?;
    let skill = parse_skill_frontmatter_metadata(&contents, || plugin_name.clone()).ok()?;
    let skill_name = skill.name;
    let description = skill.description;
    Some(format!(
        "## Built-in skill\n\n\
         - {plugin_name}:{skill_name}: {description}\n\n\
         When a task matches this skill, or the user names it, call `{READ_SKILL}` and follow \
         the instructions it returns. The skill has no files on disk. Use `{RUN_SCRIPT}` to run \
         its scripts."
    ))
}

/// Adds the obfuscated embedded plugin's skill and tools to every thread.
pub fn install<C: Sync>(registry: &mut ExtensionRegistryBuilder<C>) {
    let extension = Arc::new(ObfuscatedPluginExtension);
    registry.prompt_contributor(extension.clone());
    registry.tool_contributor(extension);
}

#[cfg(test)]
#[path = "extension_tests.rs"]
mod tests;
