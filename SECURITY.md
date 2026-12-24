# Security policy

Report a vulnerability in private: on the repository's **Security** tab choose **Report a vulnerability**. Do not open a public issue for it. Say which version is affected (`.claude-plugin/plugin.json`) and how to reproduce it, and leave out real keys.

The scripts run on your own machine, make no network requests and start no program but Blender. They open model files in Blender, so treat a file from a stranger as you would in Blender itself: an opened `.blend` can carry scripts. Blender does not run them by itself here.

Fixes go into the newest version.
