
import asyncio

from app.agent.factory import create_agent_runtime


async def main():

    runtime = create_agent_runtime()

    try:

        service = runtime.agent

        print("=" * 55)
        print("DELLIVERY HYBRID AI AGENT")
        print("=" * 55)

        awb = input("Test AWB: ").strip()

        reason = input(
            "NDR reason [CUSTOMER_NOT_REACHABLE]: "
        ).strip()

        reason = reason or "CUSTOMER_NOT_REACHABLE"

        language = input(
            "Language [en/hi/hinglish/ta]: "
        ).strip().lower()

        language = language or "en"

        session, opening = service.rule_agent.start(
            awb=awb,
            reason_code=reason,
            language=language
        )

        print("\nAgent:", opening.text)

        print("Mode:", "LLM enabled" if runtime.llm_client else "Rules-only")

        while True:

            message = input("\nCustomer: ").strip()

            if message.lower() == "exit":
                break

            try:

                result = await service.handle(
                    session,
                    message,
                    brand_id="default",
                    allowed_actions=[
                        "reattempt",
                        "address_update",
                        "prepaid",
                        "rto"
                    ]
                )

                print("\nAgent:", result.response.text)

                print("Source:", result.source)

                print("State:", result.response.state)

                print("Intent:", result.response.intent)

                if result.response.action:

                    print("\nCONFIRMED ACTION:")
                    print(result.response.action)

                    print(
                        "Simulation only: "
                        "the TMS was NOT modified."
                    )

            except Exception as exc:

                print(
                    "Message processing failed:",
                    type(exc).__name__
                )

                print(
                    "Please escalate this conversation "
                    "rather than guessing an outcome."
                )

    finally:

        await runtime.close()


if __name__ == "__main__":
    asyncio.run(main())
