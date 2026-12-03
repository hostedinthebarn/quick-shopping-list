"""Conversation agent for Quick Shopping List."""

from __future__ import annotations

from typing import Literal

from homeassistant.components import conversation
from homeassistant.components.conversation import (
    ConversationInput,
    ConversationResult,
    HOME_ASSISTANT_AGENT,
)
from homeassistant.helpers import intent

from .coordinator import QuickShoppingListManager
from .parsing import (
    extract_start_capture_tag,
    extract_single_shot_item,
    is_start_capture_command,
    is_stop_capture_command,
    parse_shopping_item,
)


class QuickShoppingListConversationAgent(conversation.AbstractConversationAgent):
    """Handle shopping-list conversations and delegate everything else."""

    def __init__(self, manager: QuickShoppingListManager) -> None:
        """Initialize the agent."""
        self._manager = manager

    @property
    def supported_languages(self) -> Literal["*"]:
        """Return supported languages."""
        return "*"

    async def async_process(self, user_input: ConversationInput) -> ConversationResult:
        """Process one Assist utterance."""
        text = user_input.text.strip()
        conversation_id = (
            user_input.conversation_id or self._manager.generate_conversation_id()
        )

        if is_start_capture_command(text):
            target_tag = extract_start_capture_tag(text)
            await self._manager.async_start_capture_session(
                conversation_id=conversation_id,
                source="assist",
                target_tag=target_tag,
            )
            return self._build_result(
                user_input,
                (
                    f"Okay. What's the first item for your {target_tag} list?"
                    if target_tag
                    else "Okay. What's the first shopping item?"
                ),
                conversation_id=conversation_id,
                continue_conversation=True,
            )

        if self._manager.is_capture_session_active(conversation_id):
            capture_session = self._manager._get_capture_session(conversation_id) or {}
            target_tag = capture_session.get("target_tag")
            if is_stop_capture_command(text):
                await self._manager.async_stop_capture_session(
                    conversation_id=conversation_id,
                    reason="completed",
                )
                return self._build_result(
                    user_input,
                    "Okay. Shopping list capture is finished.",
                    conversation_id=conversation_id,
                )

            parsed_item = parse_shopping_item(text)
            if not parsed_item.item_name:
                await self._manager.async_start_capture_session(
                    conversation_id=conversation_id,
                    source="assist",
                )
                return self._build_result(
                    user_input,
                    "I didn't catch that. What's the next shopping item?",
                    conversation_id=conversation_id,
                    continue_conversation=True,
                )

            await self._manager.async_add_item(
                name=parsed_item.item_name,
                quantity=parsed_item.quantity,
                notes="",
                source="assist",
                voice_transcript=text,
                tags=[target_tag] if target_tag else [],
            )
            await self._manager.async_start_capture_session(
                conversation_id=conversation_id,
                source="assist",
                target_tag=target_tag,
            )
            quantity_prefix = (
                f"{parsed_item.quantity} " if parsed_item.quantity else ""
            )
            return self._build_result(
                user_input,
                (
                    f"Added {quantity_prefix}{parsed_item.item_name} to your {target_tag} list. What's the next item?"
                    if target_tag
                    else f"Added {quantity_prefix}{parsed_item.item_name}. What's the next shopping item?"
                ),
                conversation_id=conversation_id,
                continue_conversation=True,
            )

        single_shot_item = extract_single_shot_item(text)
        if single_shot_item is not None:
            raw_item, target_tag = single_shot_item
            parsed_item = parse_shopping_item(raw_item)
            if not parsed_item.item_name:
                return self._build_result(
                    user_input,
                    "I couldn't tell what shopping item to add.",
                    conversation_id=conversation_id,
                )

            await self._manager.async_add_item(
                name=parsed_item.item_name,
                quantity=parsed_item.quantity,
                notes="",
                source="assist",
                voice_transcript=text,
                tags=[target_tag] if target_tag else [],
            )
            quantity_prefix = (
                f"{parsed_item.quantity} " if parsed_item.quantity else ""
            )
            return self._build_result(
                user_input,
                (
                    f"Added {quantity_prefix}{parsed_item.item_name} to your {target_tag} list."
                    if target_tag
                    else f"Added {quantity_prefix}{parsed_item.item_name} to your shopping list."
                ),
                conversation_id=conversation_id,
            )

        return await conversation.async_converse(
            hass=self._manager.store.hass,
            text=text,
            conversation_id=user_input.conversation_id,
            context=user_input.context,
            language=user_input.language,
            agent_id=HOME_ASSISTANT_AGENT,
            device_id=user_input.device_id,
            satellite_id=user_input.satellite_id,
            extra_system_prompt=user_input.extra_system_prompt,
        )

    def _build_result(
        self,
        user_input: ConversationInput,
        speech: str,
        *,
        conversation_id: str | None,
        continue_conversation: bool = False,
    ) -> ConversationResult:
        """Build a standard Assist response."""
        response = intent.IntentResponse(language=user_input.language)
        response.async_set_speech(speech)
        return ConversationResult(
            response=response,
            conversation_id=conversation_id,
            continue_conversation=continue_conversation,
        )
