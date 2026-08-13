import requests
from typing import Any, List, Optional

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import (
    AIMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage
)
from langchain_core.outputs import ChatResult, ChatGeneration


class HCLChatModel(BaseChatModel):
    api_key: str
    base_url: str
    temperature: float = 0.0
    max_tokens: int = 500

    @property
    def _llm_type(self) -> str:
        return "hcl-chat-model"

    def _generate(
        self,
        messages: List[Any],
        stop: Optional[List[str]] = None,
        run_manager: Optional[Any] = None,
        tools: Optional[List[Any]] = None,
        **kwargs: Any,
    ) -> ChatResult:

        formatted_messages = []

        for message in messages:
            if isinstance(message, HumanMessage):
                formatted_messages.append({"role": "user", "content": message.content})

            elif isinstance(message, AIMessage):
                formatted_messages.append({"role": "assistant", "content": message.content})

            elif isinstance(message, SystemMessage):
                formatted_messages.append({"role": "system", "content": message.content})

            elif isinstance(message, ToolMessage):
                formatted_messages.append({
                    "role": "tool",
                    "content": message.content,
                    "tool_call_id": message.tool_call_id
                })

        payload = {
            "messages": formatted_messages,
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
        }

        #IMPORTANT: Pass tool schemas to HCL
        if tools:
            payload["tools"] = tools

        response = requests.post(
            self.base_url,
            headers={
                "api-key": self.api_key,
                "Content-Type": "application/json",
            },
            json=payload,
        )

        result = response.json()

        if "choices" not in result:
            raise Exception(f"HCL API Error: {result}")

        message_data = result["choices"][0]["message"]

        #Handle tool calls properly
        if "tool_calls" in message_data:
            return ChatResult(
                generations=[
                    ChatGeneration(
                        message=AIMessage(
                            content="",
                            additional_kwargs={
                                "tool_calls": message_data["tool_calls"]
                            }
                        )
                    )
                ]
            )

        content = message_data.get("content", "")

        return ChatResult(
            generations=[
                ChatGeneration(
                    message=AIMessage(content=content)
                )
            ]
        )