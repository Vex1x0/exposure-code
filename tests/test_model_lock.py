"""Model lock: a manual provider choice survives every message.

The providers are faked, so the test checks the routing (which provider is
called and what the sidebar shows), not the network.
"""
import asyncio
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from helpers import isolated_memory  # noqa: E402


async def wait_for(pilot, condition, tries=120):
    for _ in range(tries):
        await pilot.pause(0.1)
        if condition():
            return True
    return False


def text_of(widget):
    return str(getattr(widget, "content", ""))


async def run():
    from textual.widgets import Static

    import providers
    from core import behavior, load_config, model_select
    from providers import cloudflare, groq, openrouter
    from ui import app as app_module
    from ui.app import ExposureApp
    from ui.session_screen import SessionScreen

    calls = []
    lines = []

    def fake(name):
        def impl(messages, config, on_delta=None):
            calls.append(name)
            return f"reply from {name}", f"{name}-model"
        return impl

    groq.ask = fake("GROQ")
    cloudflare.ask = fake("CLOUDFLARE")
    openrouter.ask = fake("OPENROUTER")
    providers.log_error = lambda where, error=None: lines.append(str(where))
    app_module.log_error = lambda where, error=None: lines.append(str(where))

    assert behavior.DEFAULTS["auto_switch"] is False
    # A manual choice wins in every mode, no scoring.
    assert model_select.choose("explain a loop", "fast", True, "cf-model")[0] \
        == "cf-model"
    assert model_select.choose("explain a loop", "thinking", True, "cf-model")[0] \
        == "cf-model"

    with tempfile.TemporaryDirectory() as folder:
        isolated_memory(folder)
        workspace = os.path.join(folder, "work")
        os.makedirs(workspace)
        app = ExposureApp(load_config(), workspace)
        app_module.save_config = lambda cfg: None

        async with app.run_test(size=(140, 45)) as pilot:
            await pilot.pause()
            app.push_screen(SessionScreen())
            await pilot.pause()
            screen = app._session_screen()

            app.select_provider_model("CLOUDFLARE", "cf-model")
            await pilot.pause()

            for text in ("hi", "hi", "create hello.txt"):
                calls.clear()
                app.send_message(text)
                assert await wait_for(pilot, lambda: not app.busy)
                assert calls == ["CLOUDFLARE"], (text, calls)
                brain = text_of(screen.query_one("#side-brain", Static))
                assert brain == "CLOUDFLARE", brain
                print(f"message {text!r}: provider calls={calls} "
                      f"sidebar BRAIN={brain}")

            # Modes never change the provider.
            app.set_mode("thinking")
            app.set_mode("fast")
            app.toggle_agent()
            assert app.state["config"]["provider"] == "CLOUDFLARE"
            assert app.manual_model == "cf-model"

            # A bad key is not a reason to switch to Groq.
            def bad_key(messages, config, on_delta=None):
                calls.append("CLOUDFLARE")
                raise providers.ProviderSkip("CLOUDFLARE", "HTTP 401 key invalid")

            cloudflare.ask = bad_key
            calls.clear()
            app.send_message("hi")
            assert await wait_for(pilot, lambda: not app.busy)
            assert calls == ["CLOUDFLARE"], calls
            brain = text_of(screen.query_one("#side-brain", Static))
            assert brain == "CLOUDFLARE", brain
            print(f"401 bad key: calls={calls} sidebar BRAIN={brain} (no Groq)")

            # A temporary 429 may fall back for this answer only.
            def busy(messages, config, on_delta=None):
                calls.append("CLOUDFLARE")
                raise providers.ProviderError("HTTP 429 rate limit")

            cloudflare.ask = busy
            calls.clear()
            app.send_message("hi")
            assert await wait_for(pilot, lambda: not app.busy)
            assert calls == ["CLOUDFLARE", "GROQ"], calls
            brain = text_of(screen.query_one("#side-brain", Static))
            assert brain == "FALLBACK: GROQ", brain
            print(f"429: calls={calls} sidebar BRAIN={brain}")

            # The next message tries the lock first again.
            cloudflare.ask = fake("CLOUDFLARE")
            calls.clear()
            app.send_message("hi")
            assert await wait_for(pilot, lambda: not app.busy)
            assert calls == ["CLOUDFLARE"], calls
            brain = text_of(screen.query_one("#side-brain", Static))
            assert brain == "CLOUDFLARE", brain
            print(f"next message: calls={calls} sidebar BRAIN={brain}")

            # And the same works for a Groq lock.
            app.select_provider_model("GROQ", "groq-model")
            await pilot.pause()
            calls.clear()
            app.send_message("hi")
            assert await wait_for(pilot, lambda: not app.busy)
            assert calls == ["GROQ"], calls
            brain = text_of(screen.query_one("#side-brain", Static))
            assert brain == "GROQ", brain
            print(f"groq lock: calls={calls} sidebar BRAIN={brain}")

    locks = [line for line in lines if line.startswith("MODEL_LOCK")]
    print()
    for line in locks:
        print(line)
    assert any("provider=cloudflare" in line and "auto_switch=false" in line
               for line in locks), locks
    assert any("provider=groq" in line for line in locks), locks
    print("MODEL LOCK PASS")


def main():
    asyncio.run(run())


if __name__ == "__main__":
    main()
