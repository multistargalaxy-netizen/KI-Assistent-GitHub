import asyncio

from .schemas import Media

OPERATIONS = {"play": "try_play_async", "pause": "try_pause_async",
              "next": "try_skip_next_async", "previous": "try_skip_previous_async"}


async def media(args: Media):
    if args.operation in {"volume_get", "volume_set", "mute", "unmute"}:
        from jarvis.tools import PowerShell, execute

        result, _ = await asyncio.to_thread(execute, PowerShell(operation=args.operation, value=args.value))
        return result

    # Import the projections of returned WinRT data types before requesting the session.
    import winrt.windows.foundation
    import winrt.windows.foundation.collections
    from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager

    async with asyncio.timeout(5):
        manager = await GlobalSystemMediaTransportControlsSessionManager.request_async()
        active = manager.get_current_session()
        if args.target == "active":
            selected = active
        else:
            selected = next((session for session in manager.get_sessions()
                             if args.target in session.source_app_user_model_id.casefold()), None)
            if selected is None and args.target == "youtube":
                # Browser sessions normally expose the browser's identity, not the tab URL.
                for session in manager.get_sessions():
                    properties = await session.try_get_media_properties_async()
                    if properties and "youtube" in f"{properties.artist} {properties.subtitle}".casefold():
                        selected = session
                        break
        if selected is None:
            if args.operation == "status":
                return {"available": False}
            raise ValueError("Keine passende Windows-Mediensitzung. Bei einem Browser-Tab ggf. die aktive Sitzung wählen.")
        if args.operation != "status" and not await getattr(selected, OPERATIONS[args.operation])():
            raise ValueError("Die Mediensitzung unterstützt diese Aktion derzeit nicht.")
        properties = await selected.try_get_media_properties_async()
        return {"available": True, "app": selected.source_app_user_model_id,
                "title": properties.title if properties else "",
                "artist": properties.artist if properties else "",
                "state": selected.get_playback_info().playback_status.name.lower()}
