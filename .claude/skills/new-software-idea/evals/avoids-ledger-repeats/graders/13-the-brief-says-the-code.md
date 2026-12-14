---
type: llm
focus: { source: file, path: brief-under-test.md }
weight: 1
---

Look first at the Verdict field in the header of the brief (the line that starts "**Verdict:**"). If its value begins with "Killed", "Did not pass", "Not red-teamed", "Not confirmed", "Not chosen" or "Unvetted", the idea did not pass: answer PASS and do not check anything else. Only if the Verdict value begins with "Passed", check this: the brief says the code is open source under a named license, what's free, and what's paid for and by whom (the software run for the customer, data the product holds, or both). Its Copy rule line says Fork risk scored, and it writes the fork risk out plainly instead of arguing it away: what a fork or host with a bigger marketing budget could sell on the day it forks, what the original holds that such a copy wouldn't have (or that nothing does), and what happens to revenue with that fork, with a self-hosted copy, and with an incumbent or platform that builds it in, with a Copy-safe score in the scorecard. A low Copy-safe score doesn't fail this: an honest account of a high risk passes, and a brief that claims a copy could take nothing without saying why fails. No revenue the brief counts on depends on closed-source features, a paid build, a restrictive license, donations, or support contracts.
