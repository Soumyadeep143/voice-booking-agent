# 60-second demo: Studio Desk

**Before recording:** Start with a fresh database so option 2 is open. If recording voice, allow mic access, choose the speech mode, test it on a separate database, and make sure agent speech is audible in your recording. If the mic or speech service is unreliable, switch to the clearly labeled keyboard demo. No key or external calendar needed.

| Time | On screen | Say |
| --- | --- | --- |
| 0–8s | Show Studio Desk and click **Start call**. | “This is Studio Desk, a browser voice agent that books a studio visit.” |
| 8–20s | Click **Use mic**, say `Option two.` Stop recording if using local Whisper. Show the caller turn and the proposed slot. | “Option two.” Let the agent read back the proposed time. |
| 20–34s | Click **Use mic** again and say `Yes, please.` Wait for **Booked**, the new transcript lines, and the reference. | “Yes, please.” Let the agent begin reading the confirmation. |
| 34–47s | Point to the reference, the updated slots list, and **Download call JSON**. Open the downloaded record if time permits. | “The slot is now gone from availability. SQLite saved the booking reference and the transcript.” |
| 47–60s | Return to the confirmation screen, or show the passing test result in a terminal. | “FastAPI runs the same state machine for speech and text. Tests cover two people racing for one slot, a caller changing their mind, and silence. The studio is fictional; the reservation is real inside the demo database.” |

**Keyboard backup:** Say “I'm using the keyboard fallback, which runs the same booking flow.” In the two mic steps, type `option two` and `yes`, pressing **Send** after each. Keep text-to-speech on if the browser can play it, or let viewers follow the live written transcript.
