# Approximate foot-use reference for drill.mov

Video SHA-256: `af76987aea6e5b2e8e0e95130cfefe0145aa4f8fc1f89a799008920fc3fad181`

The player described the following **windows**, not individual frame-accurate
contacts. They should not be turned into a contact count or used as exact
training labels:

| Approximate time | Player report |
| --- | --- |
| 2.0–2.7 s | Right foot |
| Around 3 s | Left foot |
| After that until about 4 s | Right foot |
| 4–5 s | Left foot |
| Around 6 s | Right foot |
| Around 7.3 s | One very brief touch; foot not specified |

I inspected 0.1-second frame sequences from 1.9–7.8 s. The ball and feet are
usually visible, but the contact frame is often obscured by the foot or ball,
and a tracked box at 2.8 s briefly sits on a foot rather than the ball. The
windows are useful for checking a future foot-use classifier, while exact
touch-event evaluation needs narrower player or frame review. The brief touch
near 7.3 s remains **foot unclear**; its time is approximate.
