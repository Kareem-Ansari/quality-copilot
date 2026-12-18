"""A small demo page: the answer, its sources, the tool calls, and a Confirm button for tickets.

    python -m app.ui        # then open http://127.0.0.1:7860
"""
import json

import gradio as gr

from app import agent, db, tools

EXAMPLES = [
    "In which cases does the line have to be stopped?",
    "How many critical defects were logged on L1 between December 1 and December 14, 2026?",
    "How many critical defects were logged on L2 between December 7 and December 13, 2026, and who must be notified about a critical defect?",
    "Open a ticket for the critical defects logged on L2 on December 10, 2026.",
    "What is the weather forecast for Detroit tomorrow?",
]


def ask(question):
    r = agent.answer(question)
    cited = [p for p in r["passages"] if p["id"] in r["citations"]]
    sources = "\n\n".join(f"**[{p['id']}]**\n\n> " + p["text"].replace("\n", "\n> ") for p in cited) or "_No document cited._"
    calls = "\n\n".join(f"`{c['name']}({c['arguments']})`\n\n```json\n{json.dumps(c['result'], indent=1)}\n```"
                        for c in r["tool_calls"]) or "_No tool called._"
    draft = r["ticket_draft"]
    draft_text = (f"**Draft ticket {draft['preview_id']}** (not saved)\n\n- Title: {draft['preview']['title']}\n"
                  f"- Severity: {draft['preview']['severity']}\n- Defect ids: {draft['preview']['defect_ids']}") if draft else ""
    footer = f"\n\n_{r['latency_s']} s, {r['tokens']} tokens_"
    return (r["answer"] + footer, sources, calls, draft_text, draft["preview_id"] if draft else "",
            gr.update(visible=bool(draft)))


def confirm(preview_id):
    result = tools.confirm_ticket(preview_id)
    if "error" in result:
        return result["error"], gr.update(visible=False)
    return f"Saved as ticket #{result['ticket_id']}: {result['title']} ({result['severity']})", gr.update(visible=False)


with gr.Blocks(title="Plant quality copilot") as demo:
    gr.Markdown("# Plant quality copilot\nAnswers from the plant's procedures with sources, pulls counts from the "
                "defect log, and drafts tickets that you confirm. Procedures and data are synthetic.")
    question = gr.Textbox(label="Question", lines=2)
    button = gr.Button("Ask", variant="primary")
    gr.Examples(EXAMPLES, inputs=question)
    answer_box = gr.Markdown(label="Answer")
    # The ticket draft and its Confirm button sit right under the answer, so the human step is never off screen
    draft_box = gr.Markdown()
    preview_state = gr.State("")
    confirm_button = gr.Button("Confirm and save this ticket", variant="primary", visible=False)
    with gr.Row():
        with gr.Column():
            gr.Markdown("### Sources")
            sources_box = gr.Markdown()
        with gr.Column():
            gr.Markdown("### Tool calls")
            calls_box = gr.Markdown()
    outputs = [answer_box, sources_box, calls_box, draft_box, preview_state, confirm_button]
    button.click(ask, question, outputs)
    question.submit(ask, question, outputs)
    confirm_button.click(confirm, preview_state, [draft_box, confirm_button])

if __name__ == "__main__":
    db.init()
    demo.launch()
