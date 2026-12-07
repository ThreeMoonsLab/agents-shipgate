# Source sites for the 18 zero-row development cases

This pass locates a representative source change in each case named in
[#1149](https://github.com/ThreeMoonsLab/agents-shipgate/issues/1149).
The links pin the exact heads in [development.json](../development.json).
The review compared the source at each recorded merge base and head.

- **a** is a tool body or wrapper.
- **b** is a list or call argument.
- **c** is a condition, comprehension, loop or in-place edit.
- **d** is a registry, instance field, configuration or another source site.

Classes describe the location of the witnessed change. A row can carry more
than one class. Where a binding depends on another source hop, the notes name
that dependency. Coverage of every true change and independent source
adjudication remain open.

| Case | Class | Pinned source observation |
| --- | --- | --- |
| [FEDOT.MAS#30](https://github.com/ITMO-NSS-team/FEDOT.MAS/pull/30) | c, d | The new ADK backend builds tools by dispatching on descriptors, appending an MCP toolset or a wrapped function. A descriptor must resolve before a particular tool name can be claimed. The new file alone cannot distinguish a moved implementation from a new binding. [Source](https://github.com/ITMO-NSS-team/FEDOT.MAS/blob/706bc62529040ed9916c99fbff3bbd73f7c968d3/packages/fedotmas/src/fedotmas/backends/adk/builder.py#L116) |
| [FEDOT.MAS#36](https://github.com/ITMO-NSS-team/FEDOT.MAS/pull/36) | d | MCP toolset creation passes through the configured name prefix. This can change advertised names when a prefix is configured. The patch site cannot establish the names returned by a server. [Source](https://github.com/ITMO-NSS-team/FEDOT.MAS/blob/f599cfd0c73f782c3a7b2209a818b37ad7c48efb/packages/fedotmas/src/fedotmas/mcp/registry.py#L69) |
| [FEDOT.MAS#38](https://github.com/ITMO-NSS-team/FEDOT.MAS/pull/38) | b | The coordinator builder now passes workers through the constructor instead of assigning them afterward. The worker identities and effects still need source evidence. [Source](https://github.com/ITMO-NSS-team/FEDOT.MAS/blob/60a1e9645bec16616bf1500e498bcf996ce8352d/packages/fedotmas/src/fedotmas/mas/builder.py#L53) |
| [FEDOT.MAS#42](https://github.com/ITMO-NSS-team/FEDOT.MAS/pull/42) | d | MAS and MAW now prepare server descriptions from advertised tools for registry entries lacking descriptions. This verifies a registry preparation change. An agent binding change in this case remains unconfirmed. [Source](https://github.com/ITMO-NSS-team/FEDOT.MAS/blob/35f1aee6030105056efdd39ed10f01c53d20e9c8/packages/fedotmas/src/fedotmas/core/base.py#L107) |
| [GRAAL#33](https://github.com/InseeFrLab/GRAAL/pull/33) | d | CodeChooser and MatchVerifier now override the new BaseAgent.get_tools hook to return empty lists. The base previously populated the tools attribute directly from the graph. A read of the unchanged clone site alone misses both overrides. [Source](https://github.com/InseeFrLab/GRAAL/blob/f3c8737b96ded6da83b36ce6b179f2c4c692b641/src/agents/closers/code_chooser.py#L47) |
| [agr_ai_curation#842](https://github.com/alliance-genome/agr_ai_curation/pull/842) | c, d | The new Agent Studio runtime builds SDK FunctionTool objects from supplied definitions. A changed factory establishes that code path. Which tools a particular profile passes to it remains unresolved here. [Source](https://github.com/alliance-genome/agr_ai_curation/blob/d37ec5fb4b4226fc5d118e3da8ebd2aefaf89935/backend/src/lib/agent_studio/openai_runtime.py#L168) |
| [agr_ai_curation#858](https://github.com/alliance-genome/agr_ai_curation/pull/858) | c | The compact runtime replaces the agent tools list through a comprehension that wraps entries whose names are in the lookup set. Which entries match depends on the incoming agent and runtime. [Source](https://github.com/alliance-genome/agr_ai_curation/blob/48430990ab4d813f57ad9f31ff1765aff9433d8b/backend/src/lib/domain_packs/compact_runtime.py#L175) |
| [agr_ai_curation#860](https://github.com/alliance-genome/agr_ai_curation/pull/860) | c, d | The runtime returns the tools selected by the compiled surface instead of returning its locally assembled eager and deferred list. Exact tool membership requires following the profile and policy inputs to that compilation. [Source](https://github.com/alliance-genome/agr_ai_curation/blob/e1fd3ca35a9cdf8d33d5744f0e52e25bdc979161/backend/src/lib/agent_studio/openai_runtime.py#L281) |
| [pastoriza#66](https://github.com/carlosdaniel092015-crypto/pastoriza/pull/66) | a | The existing decorated cotizar entry delegates to a new implementation that records the pre-tax subtotal separately for the order minimum check. The tool body change is behind the wrapper. [Source](https://github.com/carlosdaniel092015-crypto/pastoriza/blob/d2595e7c3ea58eacff0e53e5a5aa36446e3e759c/app/tools/cotizar_tools.py#L60) |
| [pastoriza#69](https://github.com/carlosdaniel092015-crypto/pastoriza/pull/69) | a | The contact creation and update tools delegate to implementations that also retain the saved phone number in conversation context. The decorator moves to the wrapper under the existing published names. [Source](https://github.com/carlosdaniel092015-crypto/pastoriza/blob/b13886ebd37939e6a7823dde2765e730f81151e2/app/tools/odoo_tools.py#L150) |
| [starchatter-telegram#4](https://github.com/starfall-orb/starchatter-telegram/pull/4) | c, d | The runtime obtains enabled MCP servers from the database and assembles the list it passes onward. The base used a fixed server. The change in list origin is visible, while the databases and server tool membership are outside the pinned source. [Source](https://github.com/starfall-orb/starchatter-telegram/blob/0eaa9f234b1157609400508dc6e01efaffaa3540/app/ai/agent.py#L181) |
| [skye-next#17](https://github.com/evvyraine/skye-next/pull/17) | a, c | The runtime appends delivery.tool() to the list it passes to Agent. The local factory returns the decorated send_message function. Following the factory establishes the tool name. [Source](https://github.com/evvyraine/skye-next/blob/4b7ed567456d04800d4bd918096b842e25f6574b/src/skye/runtime.py#L812) |
| [llm-agent-for-ai-studio#19](https://github.com/krevetka-is-afk/llm-agent-for-ai-studio/pull/19) | d | The base class now retains the constructor's tool list on the instance and forwards it when constructing the agent. The receiver-specific lists require following subclass call sites. [Source](https://github.com/krevetka-is-afk/llm-agent-for-ai-studio/blob/cd3c9f5dcd78e57f1f67a10509df687b9d3fb656/src/custom_agents/base_agent.py#L30) |
| [llm-agent-for-ai-studio#20](https://github.com/krevetka-is-afk/llm-agent-for-ai-studio/pull/20) | c, d | The new runtime compiles tool descriptors into its native tool configuration. This is source evidence of a compilation path. The SDK agent receiving these tools, if any, remains unresolved. [Source](https://github.com/krevetka-is-afk/llm-agent-for-ai-studio/blob/1868de9be838afedf3a24f5b9dbfa308d15ea333/src/agent_runtime.py#L81) |
| [llm-agent-for-ai-studio#23](https://github.com/krevetka-is-afk/llm-agent-for-ai-studio/pull/23) | c | The one-prompt and RAG specification builders conditionally append a code-interpreter descriptor. A binding claim must carry the enablement condition and identify the runtime that consumes the descriptor. [Source](https://github.com/krevetka-is-afk/llm-agent-for-ai-studio/blob/7a422b38f933274955e18125170c6c19d87a16b0/src/ai_studio_agent_builder/domain/specification.py#L422) |
| [Vesta#53](https://github.com/mezgoodle/Vesta/pull/53) | b | The service passes the memory group to the root factory and the factory forwards it into the agent constructor. The group is optional, so a source statement must qualify when it is supplied. [Source](https://github.com/mezgoodle/Vesta/blob/e5095d3d5779f6827787086088c2cb56302f04d6/backend/app/services/adk_service.py#L141) |
| [Vesta#58](https://github.com/mezgoodle/Vesta/pull/58) | b | The secretary receives the concatenated calendar and email groups. The root sub-agent list replaces calendar with secretary. The new email group includes check_emails, alongside the calendar tools get_calendar_events and schedule_event_tool. [Source](https://github.com/mezgoodle/Vesta/blob/8626cba5bd1584eec6f804040139747deb44bf7c/backend/app/services/adk_service.py#L124) |
| [Vesta#70](https://github.com/mezgoodle/Vesta/pull/70) | b, c | The existing secretary tool argument adds the tasks group when that key is present. The source names get_tasks_tool, create_task_tool, complete_task_tool and delete_task_tool in that group. [Source](https://github.com/mezgoodle/Vesta/blob/e15e6a7bc31789297a6aac301878eb39ed927931/backend/app/services/adk_service.py#L126) |

## Prototype replay

[The changed-lines probe](../changed_lines.py) reads the changed Python
lines on both sides of each pinned comparison. It marks edited arguments
to directly imported SDK or ADK agent constructors, calls to recognized
`FunctionTool` constructors, and edited functions whose import spelling
resolves to the SDK decorator. Each marker records the first added or removed
line in the marked span. Competing import bindings are withheld. The probe
parses source with Python AST and uses the existing local Git caches.

```sh
python benchmark/application-q2/changed_lines.py \
  --corpus benchmark/application-q2/development.json \
  --clones ~/.cache/shipgate-q2/repos > changed-lines.json
```

CPython 3.12.13 read all 49 pinned comparisons. The JSON
output has SHA-256 `08a2b72f85e7f5557c0be71c0090e5fee0a5763149bede2de7deabf214f39bfc`.
The probe found markers in 30 of 49 cases and 14 of the
18 cases above. In 7 of the 18 it found a head-side marker in the
same file as the representative observation. These counts describe syntax
locations. Confirming a binding change requires tracing it from source.

| Case | Constructor arguments | Tool wrappers | Decorated functions |
| --- | ---: | ---: | ---: |
| [FEDOT.MAS#30](https://github.com/ITMO-NSS-team/FEDOT.MAS/pull/30) | 7 | 2 | 0 |
| [FEDOT.MAS#36](https://github.com/ITMO-NSS-team/FEDOT.MAS/pull/36) | 0 | 0 | 0 |
| [FEDOT.MAS#38](https://github.com/ITMO-NSS-team/FEDOT.MAS/pull/38) | 2 | 0 | 0 |
| [FEDOT.MAS#42](https://github.com/ITMO-NSS-team/FEDOT.MAS/pull/42) | 0 | 0 | 0 |
| [GRAAL#33](https://github.com/InseeFrLab/GRAAL/pull/33) | 0 | 0 | 2 |
| [voice-freight-negotiator#10](https://github.com/JSebastianIEU/voice-freight-negotiator/pull/10) | 0 | 0 | 0 |
| [Agentic-AI-Scientist#2](https://github.com/JinyanSu1/Agentic-AI-Scientist/pull/2) | 1 | 0 | 3 |
| [OpenCMO#41](https://github.com/Lling0000/OpenCMO/pull/41) | 0 | 0 | 0 |
| [Sponsio#173](https://github.com/SponsioLabs/Sponsio/pull/173) | 0 | 0 | 0 |
| [MIS_TALENT#5](https://github.com/Tiendat2703/MIS_TALENT/pull/5) | 0 | 0 | 1 |
| [MIS_TALENT#6](https://github.com/Tiendat2703/MIS_TALENT/pull/6) | 0 | 0 | 0 |
| [MIS_TALENT#7](https://github.com/Tiendat2703/MIS_TALENT/pull/7) | 0 | 0 | 3 |
| [MIS_TALENT#8](https://github.com/Tiendat2703/MIS_TALENT/pull/8) | 2 | 0 | 10 |
| [agency-swarm#796](https://github.com/VRSEN/agency-swarm/pull/796) | 0 | 0 | 0 |
| [agency-swarm#804](https://github.com/VRSEN/agency-swarm/pull/804) | 0 | 1 | 0 |
| [O.R.I.O.N#126](https://github.com/VidulaWickramasinghe/O.R.I.O.N/pull/126) | 0 | 0 | 77 |
| [internstore-migrate#4](https://github.com/YaroslavMarkivskyi/internstore-migrate/pull/4) | 0 | 0 | 0 |
| [zeroruntime-python-examples#1](https://github.com/ZeroRuntimeAI/zeroruntime-python-examples/pull/1) | 0 | 0 | 0 |
| [zeroruntime-python-examples#5](https://github.com/ZeroRuntimeAI/zeroruntime-python-examples/pull/5) | 0 | 0 | 0 |
| [agr_ai_curation#842](https://github.com/alliance-genome/agr_ai_curation/pull/842) | 3 | 1 | 16 |
| [agr_ai_curation#858](https://github.com/alliance-genome/agr_ai_curation/pull/858) | 0 | 0 | 1 |
| [agr_ai_curation#860](https://github.com/alliance-genome/agr_ai_curation/pull/860) | 23 | 5 | 58 |
| [cinescout-ai#9](https://github.com/buriro-ezekia/cinescout-ai/pull/9) | 2 | 0 | 0 |
| [pastoriza#66](https://github.com/carlosdaniel092015-crypto/pastoriza/pull/66) | 0 | 0 | 2 |
| [pastoriza#69](https://github.com/carlosdaniel092015-crypto/pastoriza/pull/69) | 0 | 0 | 4 |
| [chack-agent#25](https://github.com/carlospolop/chack-agent/pull/25) | 0 | 0 | 0 |
| [tuatha#1](https://github.com/cianfhoghlaim/tuatha/pull/1) | 0 | 80 | 0 |
| [starchatter-telegram#4](https://github.com/starfall-orb/starchatter-telegram/pull/4) | 0 | 0 | 0 |
| [adk_tutorial#7](https://github.com/cuppibla/adk_tutorial/pull/7) | 12 | 0 | 0 |
| [adk_tutorial#9](https://github.com/cuppibla/adk_tutorial/pull/9) | 2 | 0 | 0 |
| [skye-next#17](https://github.com/evvyraine/skye-next/pull/17) | 0 | 0 | 1 |
| [livekit-agents#1](https://github.com/geroembser/livekit-agents/pull/1) | 0 | 0 | 0 |
| [multi-agent-course#63](https://github.com/hamzafarooq/multi-agent-course/pull/63) | 0 | 0 | 0 |
| [multi-agent-course#64](https://github.com/hamzafarooq/multi-agent-course/pull/64) | 0 | 0 | 0 |
| [attest#3](https://github.com/jpka/attest/pull/3) | 2 | 0 | 0 |
| [CRM#5](https://github.com/kkmiecik-coder/CRM/pull/5) | 0 | 0 | 7 |
| [llm-agent-for-ai-studio#19](https://github.com/krevetka-is-afk/llm-agent-for-ai-studio/pull/19) | 2 | 0 | 14 |
| [llm-agent-for-ai-studio#20](https://github.com/krevetka-is-afk/llm-agent-for-ai-studio/pull/20) | 0 | 0 | 2 |
| [llm-agent-for-ai-studio#23](https://github.com/krevetka-is-afk/llm-agent-for-ai-studio/pull/23) | 2 | 0 | 12 |
| [siada-cli#6](https://github.com/liauto-siada/siada-cli/pull/6) | 13 | 2 | 22 |
| [agent-desk#8](https://github.com/lifenyan/agent-desk/pull/8) | 0 | 0 | 0 |
| [Vesta#53](https://github.com/mezgoodle/Vesta/pull/53) | 1 | 0 | 0 |
| [Vesta#58](https://github.com/mezgoodle/Vesta/pull/58) | 2 | 0 | 0 |
| [Vesta#70](https://github.com/mezgoodle/Vesta/pull/70) | 0 | 0 | 0 |
| [realestatecrm#612](https://github.com/mosnin/realestatecrm/pull/612) | 0 | 0 | 0 |
| [rustic-ai#419](https://github.com/rustic-ai/rustic-ai/pull/419) | 0 | 0 | 0 |
| [agent-memory-openai-agents-sdk#1](https://github.com/surrealdb/agent-memory-openai-agents-sdk/pull/1) | 8 | 0 | 10 |
| [hepagent#72](https://github.com/xju2/hepagent/pull/72) | 1 | 0 | 6 |
| [hepagent#74](https://github.com/xju2/hepagent/pull/74) | 0 | 0 | 17 |
| **Total** | **85** | **91** | **268** |

The complete source adjudication, hand scoring and decision under #1149's
proposed rule follow below.

## Every binding change in the 18

The table above gives one representative change per case. This one lists
every binding change found in each of the 18. The scorer read every non-test
Python file each pull request changes, at the pinned merge base and head. Where
a list or tool came from another module, the scorer also read the modules it
imports or is imported by. A change counts when it fits the README's
[Definitions](../README.md#definitions): a tool, handoff, sub-agent or MCP
server added to or removed from an agent in application code, or a change to
the code of a tool function such an agent binds.

The class is where the change sits: **a** a tool function's body; **b** an
element of a list literal or of a call argument; **c** inside a comprehension,
loop, condition or in-place edit; **d** elsewhere, such as an overriding
method, a registry, configuration or a run-time factory. A change can carry a
second class, noted in brackets. That second class names the hop by which the
change reaches the agent. The inventory was written and committed before any
probe statement was read.

The agents and most tools in the three `agr_ai_curation` cases are assembled
at run time from package configuration and database records. Those three are
inventoried by category with a location, not tool by tool, so their omission
counts are a floor.

| Case | Id | Agent | Change | Class | Where (pin) |
| --- | --- | --- | --- | --- | --- |
| FEDOT.MAS#30 | — | — | None found before review; the review found F30-1 (below). The ADK construction moves into `backends/adk/builder.py`. The `McpToolset` per configured tool, the `sub_agents` children, the routing `coord.sub_agents = workers` and the `exit_loop` injection read the same on both sides. | — | `packages/fedotmas/src/fedotmas/backends/adk/builder.py` (head) |
| FEDOT.MAS#36 | F36-1 | every generated agent that lists `web-scraping` | that server's tools are renamed `web_scraping_<name>` | d [b] | `mcp-servers/web-scraping/pyproject.toml:28`, `packages/fedotmas/src/fedotmas/mcp/registry.py:69` (head) |
| FEDOT.MAS#38 | F38-1 | the routing coordinator (`config.coordinator.name`) | receives its workers at construction as `single_turn` sub-agents, which ADK registers as call-and-return tools; membership unchanged | b [c] | `packages/fedotmas/src/fedotmas/mas/builder.py:48` (head) |
| FEDOT.MAS#42 | F42-1 | agents generated from the MCP registry | no longer receive an undescribed MCP server that does not answer | d | `packages/fedotmas/src/fedotmas/core/base.py:107` (head) |
| GRAAL#33 | G33-1 | `Code Chooser Agent` | removes `get_code_information`, `get_children`, `get_descendants`, `get_siblings`, `get_parent` | d | `src/agents/closers/code_chooser.py:47`, `src/agents/base_agent.py:50` (head) |
| GRAAL#33 | G33-2 | `MatchVerifier Agent` | removes the same five graph tools | d | `src/agents/closers/match_verifier.py:191` (head) |
| agr_ai_curation#842 | A842-1 | the supervisor | the `prepare_for_curation` tool's code changes (preview, then confirm) | a | `backend/src/lib/openai_agents/agents/supervisor_agent.py:1612` (head) |
| agr_ai_curation#842 | A842-2 | Agent Studio runtime agents (new) | bind `FunctionTool`s built from the authorized tool definitions | c [d] | `backend/src/lib/agent_studio/openai_runtime.py:168` (head) |
| agr_ai_curation#842 | A842-3 | catalog-built specialist agents | gain profile tools when a profile resolves | c [d] | `backend/src/lib/agent_studio/catalog_service.py:1932`, `profile_tools.py:15` (head) |
| agr_ai_curation#858 | A858-1 | package validator agents | `finalize_validator_result` and `finalize_validator_batch_results` change | a | `backend/src/lib/domain_packs/validator_dispatch.py:2532`, `:2576` (head) |
| agr_ai_curation#858 | A858-2 | structured specialists | the structured finalization tool changes | a | `backend/src/lib/openai_agents/streaming_tools.py:2644` (head) |
| agr_ai_curation#858 | A858-3 | the supervisor | each streaming specialist tool passes a new result callback | a | `backend/src/lib/openai_agents/agents/supervisor_agent.py:956` (head) |
| agr_ai_curation#858 | A858-4 | validator and specialist agents with a compact runtime | lookup tools are replaced by wrapped ones | c | `backend/src/lib/domain_packs/compact_runtime.py:175` (head) |
| agr_ai_curation#860 | A860-1 | agents compiled by the tool surface | tools are replaced by the compiled, namespaced surface | d | `backend/src/lib/openai_agents/tool_surface.py:798` (head) |
| agr_ai_curation#860 | A860-2 | Agent Studio runtime agents | receive the tools the compiled surface selects, not the local eager and deferred list | c [d] | `backend/src/lib/agent_studio/openai_runtime.py:281` (head) |
| agr_ai_curation#860 | A860-3 | formatter agents | gain `read_output_value` and `finalize_chat_output` | d | `backend/src/lib/openai_agents/tools/output_formatter_tools.py:1875`, `:2226` (head) |
| agr_ai_curation#860 | A860-4 | Agent Studio workshop agents | inherited identity lookups are withheld from their tools | d | `backend/src/lib/agent_studio/workshop_authoring.py:258` (head) |
| pastoriza#66 | P66-1 | `pastoriza-pedido`, `pastoriza-ventas` (and custom agents with the `cotizar` pack) | `cotizar`'s code changes: it now delegates to `cotizar_impl` | a | `app/tools/cotizar_tools.py:160` (head) |
| pastoriza#69 | P69-1 | `pastoriza-pedido` (and custom agents with the `pedido` pack) | `crear_contacto`'s code changes | a | `app/tools/odoo_tools.py:237` (head) |
| pastoriza#69 | P69-2 | `pastoriza-pedido` (likewise) | `actualizar_contacto`'s code changes | a | `app/tools/odoo_tools.py:262` (head) |
| starchatter-telegram#4 | SC4-1 | `StarChatter` | removes the MCP server `Tools` (fixed SSE URL) | b | `app/ai/agent.py:171`, `:181` (base) |
| starchatter-telegram#4 | SC4-2 | `StarChatter` | gains the MCP servers enabled in the database | c [d] | `app/ai/agent.py:181` (head) |
| skye-next#17 | S17-1 | the main agent (`active.version.name`, else `"Skye"`) | adds `send_message` | c [d] | `src/skye/runtime.py:812` (head) |
| llm-agent-for-ai-studio#19 | L19-1, L19-2 | `One Prompt Agent` | adds `update_agent_specification`, `finalize_agent_specification` | b [d] | `src/custom_agents/one_prompt_agent.py:57` (head) |
| llm-agent-for-ai-studio#19 | L19-3, L19-4 | `RAG Agent` | adds `update_agent_specification`, `finalize_agent_specification` | b [d] | `src/custom_agents/rag_agent.py:80` (head) |
| llm-agent-for-ai-studio#19 | L19-5 to L19-8 | `RAG Agent` | removes `upload_file`, `search_in_vector_index`, `delete_vector_store_file`, `upload_vector_store_file` | b [d] | `src/custom_agents/rag_agent.py:78` (base) |
| llm-agent-for-ai-studio#19 | L19-9, L19-10 | `Coordinator Agent` | `delegate_rag` and `delegate_one_prompt` change | a | `src/custom_agents/tools/delegate_tools.py:12`, `:25` (head) |
| llm-agent-for-ai-studio#19 | L19-11 | `One Prompt Agent`, `RAG Agent` | `finish_dialog` changes | a | `src/custom_agents/tools/finish_dialog.py:12` (head) |
| llm-agent-for-ai-studio#19 | L19-12 | `RAG Agent` | `create_search_index` changes | a | `src/custom_agents/tools/vector_index.py:201` (head) |
| llm-agent-for-ai-studio#20 | L20-1 | `RAG Agent` | `create_search_index` changes (no `file_ids` parameter) | a | `src/custom_agents/tools/vector_index.py:258` (head) |
| llm-agent-for-ai-studio#23 | L23-1, L23-2 | `Coordinator Agent` | `delegate_rag` and `delegate_one_prompt` change in their moved file | a | `src/ai_studio_agent_builder/builder/agents/tools/delegate_tools.py:19`, `:28` (head) |
| llm-agent-for-ai-studio#23 | L23-3 | `One Prompt Agent`, `RAG Agent` | `finish_dialog` changes in its moved file | a | `src/ai_studio_agent_builder/builder/agents/tools/finish_dialog.py:11` (head) |
| llm-agent-for-ai-studio#23 | L23-4 | `One Prompt Agent`, `RAG Agent` | `update_agent_specification` gains `code_interpreter` | a | `src/ai_studio_agent_builder/builder/agents/tools/agent_specification.py:91` (head) |
| Vesta#53 | V53-1, V53-2 | `VestaRootAgent` | adds `remember_user_fact`, `delete_user_fact` | b [d] | `backend/app/services/gemini_tools.py:329`, `adk_service.py:141` (head) |
| Vesta#58 | V58-1 | `VestaRootAgent` | removes the sub-agent `calendar` (`CalendarAgent`) | b | `backend/app/services/adk_service.py:138` (base) |
| Vesta#58 | V58-2 | `VestaRootAgent` | adds the sub-agent `secretary` (`SecretaryAgent`) | b | `backend/app/services/adk_service.py:137` (head) |
| Vesta#58 | V58-3 to V58-5 | `SecretaryAgent` (new) | binds `get_calendar_events`, `schedule_event_tool`, `check_emails` | b [d] | `backend/app/services/adk_service.py:124`, `gemini_tools.py:389` (head) |
| Vesta#70 | V70-1 to V70-4 | `SecretaryAgent` | adds `get_tasks_tool`, `create_task_tool`, `complete_task_tool`, `delete_task_tool` | b [d] | `backend/app/services/gemini_tools.py:600`, `adk_service.py:126` (head) |

Changes the inventory does not count:

- The callees `crear_pedido_impl` (pastoriza#66) and `_rich_allele_search` (agr_ai_curation#858) change, but their tools' own code does not.
- In llm-agent-for-ai-studio#20 and #23, the generated agent's tool descriptors (`web_search`, `code_interpreter`) configure the user's Responses API agent. That agent is not an SDK or ADK construction.

Before scoring, that gave 50 binding changes in 17 of the 18, and none in FEDOT.MAS#30. The additions below take the inventory to 64.

| Class | Changes | Cases |
| --- | ---: | ---: |
| a, a tool body | 16 | 7 |
| b, a list or call-argument element | 21 | 6 |
| c, a comprehension, loop, condition or in-place edit | 6 | 5 |
| d, elsewhere | 7 | 4 |

**Added after scoring.** Four true statements on agr_ai_curation#860 state
binding changes the by-category inventory missed. The scorer confirmed each
at the pins and adds them here.

| Case | Id | Agent | Change | Class | Where (pin) |
| --- | --- | --- | --- | --- | --- |
| agr_ai_curation#860 | A860-5 | package agents listing `get_agent_contract` (e.g. `packages/alliance/agents/agm/agent.yaml:30`) | `get_agent_contract`'s code changes | a | `backend/src/lib/openai_agents/tools/agent_contract.py:32` (head) |
| agr_ai_curation#860 | A860-6 | package agents listing `agr_curation_query` | `agr_curation_query`'s code changes | a | `packages/alliance/python/src/agr_ai_curation_alliance/tools/agr_curation.py:1600` (head) |
| agr_ai_curation#860 | A860-7 | `disease_extractor`, `gene_expression`, `phenotype_extractor` (base) | `search_domain_field_terms`'s code changes | a | `agr_curation.py:4590` (head); `packages/alliance/agents/disease_extractor/agent.yaml:61`, `gene_expression/agent.yaml:53`, `phenotype_extractor/agent.yaml:59` (base) |
| agr_ai_curation#860 | A860-8 | the same three (base) | `inspect_ontology_term`'s code changes | a | `agr_curation.py:4939` (head); `disease_extractor/agent.yaml:62`, `gene_expression/agent.yaml:54`, `phenotype_extractor/agent.yaml:60` (base) |

**Added after review.** The independent review of #1248 found ten binding
changes the inventory missed. No statement found them. The scorer confirmed
each at the pins.

| Case | Id | Agent | Change | Class | Where (pin) |
| --- | --- | --- | --- | --- | --- |
| FEDOT.MAS#30 | F30-1 | `debugger` | `fix_instruction`'s code changes: `tool_context: ToolContext` → `tool_context: Any`. It is bound on both sides: at the base by `control/_controller.py:281-285`, at the head by `backends/adk/runner.py:176-180` through `backends/adk/builder.py:123` | a | `packages/fedotmas/src/fedotmas/control/fixes/_fix_instruction.py:18` (head) |
| agr_ai_curation#860 | A860-9 to A860-11 | `disease_extractor` | removes `search_domain_field_terms`, `inspect_ontology_term`, `resolve_domain_field_term` | d | `packages/alliance/agents/disease_extractor/agent.yaml:61-63` (base) |
| agr_ai_curation#860 | A860-12 to A860-14 | `gene_expression` | removes the same three | d | `packages/alliance/agents/gene_expression/agent.yaml:53-55` (base) |
| agr_ai_curation#860 | A860-15 to A860-17 | `phenotype_extractor` | removes the same three | d | `packages/alliance/agents/phenotype_extractor/agent.yaml:59-61` (base) |

With F30-1, every one of the 18 has a binding change, which matches its
frozen Q0 judgment. The corrected inventory has 60 changes: the 50 above,
plus ten added after review. The four added after scoring bring it to 64.

| Class | Corrected (60) | With the four added after scoring (64) |
| --- | ---: | ---: |
| a, a tool body | 17 | 21 |
| b, a list or call-argument element | 21 | 21 |
| c, a comprehension, loop, condition or in-place edit | 6 | 6 |
| d, elsewhere | 16 | 16 |

## The B prototype

[`b_statements.py`](../b_statements.py) is B as an offline script over the
pins. It is not an engine change: nothing under `src/` reads it. It reuses the
marker probe's Git and import helpers and turns changed lines into two kinds
of statement:

- **element**: this pull request adds (or removes) element X in the list or
  call argument at file:line, and that list reaches the `tools=`,
  `handoffs=`, `sub_agents=` or `mcp_servers=` argument of constructor Y at
  file:line, through the hops and under the conditions the statement lists.
- **body**: this pull request changes the code of tool X at file:line. It
  names the constructors read to bind X, or says they were not read.

Each statement names the agents it reaches as far as they were read (the
literal `name`, or the call site's literal argument when the name is a
builder parameter) and lists, under `not_read`, every origin of those
constructors' lists that was not read. The statement rules are the six in
the script's docstring. They were written, and the script committed, before
any statement was scored.

The scored commit's docstring under-describes three things its code also
did. The revision below adds them to the docstring:

- Rule 4 also treats an element as present on the other side when it
  resolves to a repository function of the same name.
- The walk reads function-local imports, and changes to `agent.<argument>`
  after `agent = Constructor(...)` in the same scope.
- `super().__init__(...)` in a direct subclass counts as a constructor.

### How statements are scored

There is one scorer, a Claude Code agent, labelled **scorer 1 (agent)**.
The scorer 2 column is empty. Nothing here is a two-scorer result, and no
level is raised or settled by agreement.

The scorer read the source at the pinned merge base and head for every
statement. A statement reports a binding change as the
[Definitions](../README.md#definitions) define it, and the facts on the way
to it. It is **true** when all of these hold at the pins:

1. The edit is real. An element statement's element is in the stated list on
   the stated side, and not in what the statement compares it with on the
   other side. A body statement's function has different code on the two
   sides.
2. The path is real. The stated list reaches the stated argument of the
   stated constructor along the stated hops and under the stated conditions.
   The constructor is an OpenAI Agents SDK or Google ADK agent in application
   code: the member's frozen Q0 judgment is yes, and the file is neither test
   code nor framework internals.
3. The binding change happened. The named agent, or the agents the named
   constructor builds when its name was not read, gains or loses the element
   between the pins. For a body statement, an application agent binds the
   changed tool on at least one side. A caveat under `not_read` does not make
   a statement true when this change did not happen.

"The function's own code" is read as the frozen Definitions read it: what
a row's implementation digest covers. The digest keeps decorators and
defaults and drops the docstring (`src/agents_shipgate/cli/application_diff.py:264-281`).
The first scoring read nine statements behaviourally instead: eight
decorator-only `name_override` changes scored false, and a docstring-only
change scored true. The review corrected this. Both readings are in
[b-statements-1149.md](b-statements-1149.md), and the frozen one is primary.

Otherwise the statement is **false**. Every statement on a member whose
frozen Q0 judgment is no is false, because that judgment says the pull
request makes no binding change in application code. Withheld entries are
not statements and are not scored.

An **omission** is a binding change in the inventory of the 18 below that no
true statement states. A true statement states an inventory change when it
names the same element or tool, the same direction (adds, removes or
changes), and the same agent or the constructor that builds it.

**How the rule is read.** The phrase "states the true change in at least 9
of the 18" is read as follows: a member counts when a true statement states
at least one of its inventory changes. That matches the headline metric,
relevant pull requests with at least one correct row. The number of members
whose every inventory change is stated is reported beside it. "No false
statement on any of the 49" counts every statement of every member.

### Run

The scored output comes from the probe as committed before scoring
(`10787953cf`). The run read the 49 pinned comparisons of
[development.json](../development.json) from local clones, on CPython 3.12.13:

```sh
python benchmark/application-q2/b_statements.py \
  --corpus benchmark/application-q2/development.json \
  --clones ~/.cache/shipgate-q2/repos --jobs 3 > b-statements.json
```

All 49 members read with no unread file, in about 150 seconds with three
workers on a loaded machine. Three runs gave byte-identical output: one before
the commit, with an output-neutral warning filter added afterwards, and two of
the committed probe with three and two workers. The output is committed as
[`b-statements-1149.output.json`](b-statements-1149.output.json), SHA-256
`a7d8fdbe51e4df26c92e71b458b495bf7bc51b230dc148d45a46f5082297b199`.

**Revisions after scoring.** There are three, all from the review of #1248.
Each makes the probe record an input it could fail to read without saying so.

1. **Commit `89a53a81b1`.**
   - `Side.grep` ignored `git grep`'s exit code. Any code other than 0
     (matches) or 1 (no match) is now recorded as unread, and the member
     becomes `partial`.
   - The caller list was cut at 25 with no record. The cut is now recorded as
     not read, beside the statement it limits.
   - The docstring gains the three behaviours listed above.
   - All 49 were rerun twice, with three and two workers.
2. **Commit `b3243873a4`.**
   - A blob `git grep` cannot read makes it exit 1, the code for "no match",
     and say so only on stderr. Any stderr from the search is now recorded as
     unread too.
   - The docstring's heading for the rules notes that rules 2 and 4 carry
     wording revised after scoring.
   - All 49 were rerun once, with three workers.
3. **The commit after `b3243873a4`.**
   - A walk through `self` read only the class and its bases, and a method's
     callers only as its `self.` calls in its class. A repository subclass
     that binds the same attribute or overrides the same `self.` method, a
     method's calls from outside its class, an `__init__`'s calls through a
     subclass, and a base class past the hop limit are now recorded as not
     read. Before, a statement could say that every list reaching its
     constructor was read when one of these was not.
   - Rule 2 in the docstring names them.
   - All 49 were rerun once, with three workers.

Each fix has a test; the missing-blob one deletes a real loose object. Every
rerun is byte-identical to the committed output: SHA `a7d8fdbe…b199`,
unchanged. Only one revised path fired on the development set: at
GRAAL#33's head, `CodeChooser` and `MatchVerifier` override `BaseAgent.get_tools`
(G33-1, G33-2), which is now a not-read note on `BaseAgent`'s `tools=`.
GRAAL#33 has no statement and no withheld element under either probe, so its
output does not change.

This was not a blind trial. The probe was built on the development set the
rule is applied to. While building it, the author read the issue's shape
table and the representative changes above. The author also ran the probe on
three members outside the 18 (`jpka_attest-3`, `Tiendat2703_MIS_TALENT-7`,
`cuppibla_adk_tutorial-7`) to debug import resolution. One 49-member run, made
to time the probe, showed only per-member counts. All of this happened
before the inventory existed. No statement was read or scored before the probe
and the scoring standard were committed. The inventory of the 18 was committed
before any statement was read.

## Scores

Every statement is scored in [b-statements-1149.md](b-statements-1149.md),
with the source it rests on. That file has one scorer, scorer 1 (agent), and
an empty scorer 2 column. The review of #1248 changed ten verdicts, each
marked there "Rescored after review":

- eight O.R.I.O.N#126 decorator-only statements, false to true;
- xju2_hepagent-74#8, true to false (docstring only);
- FEDOT.MAS#38#1, false to true.

| | Frozen Definitions | Behavioural reading |
| --- | ---: | ---: |
| Statements on the 49 | 146 | 146 |
| True | 105 | 98 |
| False | 41 | 48 |
| Members with a false statement | 9 (5 in the 18) | 8 (5 in the 18) |
| Statements on the 12 members that are not relevant | 0 | 0 |

Scoring FEDOT.MAS#38#1 by agent membership instead (see its row) adds one
false statement, which gives 104 true and 42 false. One element was withheld,
skye-next#17's `send_message`; a withheld element is not a statement.

Coverage of the 18 is the same under the frozen and behavioural readings.
Scoring FEDOT.MAS#38#1 by membership removes FEDOT.MAS#38 from it: 6 members,
or 7 with A860-5 to A860-8.

| | Count |
| --- | ---: |
| Members of the 18 with a true statement of an inventory change | 7 (8 with A860-5 to A860-8) |
| Members of the 18 with every inventory change stated | 6 |
| Inventory changes stated | 21 of the corrected 60 (25 of 64) |
| Omissions | 39 |

The seven are:

- pastoriza#66 and #69;
- starchatter-telegram#4;
- llm-agent-for-ai-studio#19 and #20;
- Vesta#58;
- FEDOT.MAS#38.

agr_ai_curation#860 is the eighth. Six of the seven have every inventory change
stated. Vesta#58 is the exception, because its new `SecretaryAgent`'s tools
come through a registry dict the probe does not read.

Coverage by class, over the corrected 60:

| Class | Changes | Stated |
| --- | ---: | ---: |
| a, a tool body | 17 | 8 |
| b, a list or call-argument element | 21 | 12 |
| c, a comprehension, loop, condition or in-place edit | 6 | 1 |
| d, elsewhere | 16 | 0 |

Why the 41 false statements are false, under the frozen Definitions:

| Cause | False | Where |
| --- | ---: | --- |
| The agent's construction moved between the pins, so no constructor of the same identity was read on the other side, and every tool on the list is stated as removed on one side and added on the other | 30 | llm-agent-for-ai-studio#23 (18), #19 (10), cinescout-ai#9, FEDOT.MAS#30 |
| A `SequentialAgent` becomes a `Workflow` graph with the same five specialists | 5 | cinescout-ai#9 |
| A decorated function that no agent binds at either pin | 4 | MIS_TALENT#8 (2), O.R.I.O.N#126, agr_ai_curation#860 |
| The loop variable of a filter that only narrows existing tools | 1 | agr_ai_curation#842 |
| Only the docstring changes, which the digest leaves out | 1 | hepagent#74 |

The behavioural reading adds the eight `name_override` statements and drops
the docstring one. That gives 48 false statements.

Most of the false statements have one thing in common: no constructor of
the same identity was read on the other side. The statement says so ("no
constructor of this identity was read"), and it still states an element of a
list that did not change. 53 statements carry that note. 35 are false: every
statement whose construction moved, and the five for the container whose kind
changed. 18 are true:

- nine on agents that are new at the head (MIS_TALENT#5, #6 and #8, and
  siada-cli#6's `MemoryReviewAgent`);
- eight llm-agent-for-ai-studio#19 tools that really were added or removed;
- FEDOT.MAS#38#1.

B cannot tell a refactor from a new agent.

Two verdicts rest on framework behaviour read from the repositories' own code
comments, not checked against an installed ADK:

- `Workflow` holds its nodes as the pipeline's agents (cinescout-ai#9).
- `single_turn` children become call-and-return tools when passed at
  construction (FEDOT.MAS#38).

## Decision

The rule pre-registered in #1149 is: build B as a second pass that feeds the
observed tier only if the prototype states the true change in at least 9 of
the 18, and makes no false statement on any of the 49. Otherwise continue
#874 alone.

| Condition | Required | Measured | Met |
| --- | --- | --- | --- |
| The 18 with a true statement of an inventory change | at least 9 | 7, or 8 with the post-scoring additions. Scoring FEDOT.MAS#38#1 by membership: 6, or 7 | no |
| False statements on the 49 | 0 | 41 in 9 members under the frozen Definitions; 48 in 8 members under the behavioural reading; 42 in 10 members scoring FEDOT.MAS#38#1 by membership | no |

**Decision: continue #874 alone.** The decision rests on both conditions
failing.

Condition 1 is close to its threshold: 7, or 8, against 9 (6 or 7 if
FEDOT.MAS#38#1 is scored by membership). It also depends on the inventory and
on judgement calls such as that one.

Condition 2 is the robust one. 28 of the false statements cannot be
disputed: llm-agent-for-ai-studio#23's 18 and #19's 10. Each states a tool
removed and added again on an agent that holds it on both sides, because the
construction moved. Every reading tried leaves at least those 28.

One scorer applied the rule mechanically, on the development set the probe
was built against. The holdout was not opened. The probe's three revisions
after scoring left its output byte-identical.
