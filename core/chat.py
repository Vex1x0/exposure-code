"""Chat loop: read what the user types and send it to the router."""
from core import log_error, memory, router
from ui import terminal


def run(config):
    """Run the chat until the user types /exit."""
    state = {"config": config, "history": memory.load_history()}
    if state["history"]:
        terminal.dim(f"Loaded {len(state['history'])} messages from memory. "
                     "Use /clear for a fresh start.")

    while True:
        try:
            text = terminal.prompt().strip()
        except KeyboardInterrupt:
            print()
            terminal.dim("Type /exit to quit.")
            continue
        except EOFError:
            print()
            break
        if not text:
            continue
        terminal.user(text)

        try:
            stream = terminal.delta if config.get("stream") else None
            if not router.route(text, state, on_delta=stream):
                break
        except KeyboardInterrupt:
            print()
            terminal.warn("Cancelled.")
        except Exception as error:
            log_error("chat loop", error)
            terminal.error(f"Unexpected error: {error} (saved to logs/error.log)")

    terminal.info("Bye.")
