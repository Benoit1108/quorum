# The README's demo: a real quorum session on the demo project, recorded with VHS.
#   vhs docs/assets/demo.tape            (from a clone of quorum-demo, quorum loaded)
# Then speed the waits up: see docs/assets/README.md.

Output docs/assets/demo-raw.mp4
Set Shell "bash"
Set FontSize 15
Set Width 1720
Set Height 980
Set Padding 18
Set Theme "GitHub Dark Dimmed"
Set TypingSpeed 45ms

Hide
Type "cd ~/code/quorum-demo && clear" Enter
Show

Type "claude" Sleep 400ms Enter
Sleep 6s
Type "/quorum 5" Sleep 600ms Enter
# Frame, then the analyst: the panel opens beside the chat and fills.
Sleep 240s
