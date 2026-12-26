# New project wizard

The New project wizard turns an idea into a written plan, then starts the build. You answer questions. AOS writes the documents, checks them, and when you approve, plans the first piece of work and starts it. The plan splits the project into **epics**: parts you can use as soon as each is built. A **coach** is the AI that asks you the questions, and a **critic** is a second AI that reads the plan and lists its faults. This guide takes you from the idea to the launch page.

Back to the [README](../README.md).

## What the wizard gives you

You pick a depth in Basics. The depth sets how many stages the plan has.

| Depth | Stages | Critic | Cost | Pick it when |
|---|---|---|---|---|
| Quick | One stage, "Quick plan": about 10 answers, 20 to 40 minutes | Not used | About $1 | A small tool, or a change you already understand |
| Standard | Explore, Brief, Design, Look, Technical, Epics, Readiness: about 50 answers, 2 to 4 hours | Reads the whole plan once, at Readiness | About $4.60 measured | Most projects |
| Thorough | The same stages as Standard | Also reads after Design and after Technical | Not measured yet; the figure on screen is a rough estimate | A large or risky project |

Costs are list-price equivalents; on a subscription they count against your usage limit.

## Before you start

- **Web app:** open **Settings**, go to **Tools**, and find **Requirements**. Set **Playwright browsers** to a folder on a drive with about 1 GB free. Visual checks and unattended epics need it.
- **Unity game:** in **Settings**, under **Tools**, set **Unity.exe** and **Editors folder**. Check that your Unity licence is valid. The launch page will ask you to tick it off.

## Worked example: meter readings

The example is a web app. You note the electricity, gas and water meter readings on paper in the hall, whenever you think of it, and type them in. The page answers one question: am I using more than usual? Its name is Meter Readings. Every step below uses this one case.

## The steps, in order

**1. New project.** Click **New project** in the top bar. Fill in:
- **Your idea:** two to four sentences. Example: "A page where I type in the meter readings I note on paper, and see whether I am using more than usual."
- **Notes or files to start from (optional):** skip it.
- **Name (the folder's name):** AOS suggests the first words of your idea. Type your own name. It is also the folder name.
- **Where:** the folder that will hold your project: type its full path, press a drive button, or press **Browse...**. Browse opens a Windows folder window on the PC that runs AOS, so in a browser on another device it shows nothing: type the path. A folder that does not exist yet is made if the one above it exists. AOS makes the project folder (the name you typed) inside it.

**Create project** stays grey until the name and folder pass the check. You get a project folder and the **Plan** tab.

**2. Basics.** Choose **Kind** from the list: Web app, Unity game or Something else. Then fill in **Means: your hours a week and money to spend** (example: "about 5 hours in all, no money"), why you are building it, and eight Yes, No or Not sure questions. Pick the **Depth** and press **Save and continue**.

Example: the readings are tied to your home, so answer **Yes** to "Does it keep personal data?". Not sure is allowed; the coach asks you about it later.

**Quick: go to step 10.** A Quick project has no Explore, Brief, Design, Look, Technical, Epics or Readiness stages. After Basics it has one stage, "Quick plan", then Launch. Press **Start this stage**. The coach speaks first and asks one question at a time; it may name a rival. The first answer takes under a minute. The draft fills in as you answer; parts marked "(open)" must be filled before you press **Approve**. Then go to step 10 and press **Start building**. Steps 3 to 9 below are for Standard and Thorough.

## Standard and Thorough

**3. Explore (optional).** Press **Start this stage** or **Skip this stage**. Skipping asks for a reason. Explore has five questions. The coach writes nothing until the last one, so **Draft** shows a placeholder until then. Approve is refused while the draft still has open placeholders.

**4. Brief.** Seven questions. Expect the coach to name a rival, such as a free app or a spreadsheet for the same job, and to ask why you build at all. Expect a real choice about where the app runs. "You decide" is fine, but think about it. The brief ends with a trial to do by hand, about one evening. It does not block the plan.

**5. Design.** Eleven questions, about 30 minutes. This is where to spend the most attention. The coach works each rule with real numbers and asks which behaviour you want. It finds cases you have not thought of. Example: what happens when the gas meter is replaced? Decide that yourself: start a new series, or keep the old readings and mark the change.

Before you approve, read the list of points the coach decided for you.

**6. Look.** Five questions. Pick a feeling and one of two directions; the coach fills in the rest. You see words, not a picture.

**7. Technical.** Three questions in plain words, such as where the readings are kept and whether the file has a password. The document is for the builders; read the parts on costs and private data.

**8. Epics.** One question: what comes first. Example: first, compare the use per day with the last few weeks; later, make a backup. The answer shows what you can do after each part.

AOS builds only what a numbered requirement names. So before it cuts the epics, the coach reads every document again and adds a requirement to the design for each thing they promise that none covers yet: a screen, a setting, a sound, a line of the look, a playtest target, how the result reaches its users. Its answer says how many it added. It changes nothing else in the design. A design section with no requirement at all is refused.

**9. Readiness.** The critic reads everything and lists faults, including anything a document promises that no requirement covers. Each fault comes with a choice. Press **Fix them all**, or name the ones to fix by number. **Ask it to fix these** is another button; it shows when the checks find an error. The fix takes a few minutes. Read the fault list before you press **Approve**; you need not follow every file name.

**10. Launch.** The launch page shows the first epic with its **Done when** list, the commands, what is due, the open tasks and the models. Example: the first epic is "compare the use per day with the last few weeks", done when the page shows the change for each of the three meters. Under "Not on this machine yet" you may see Playwright for a web app: you can start without it, but the browser checks then do not run. Press **Done** on a setup task you have done, such as the Unity licence, or **Does not apply**. Open matters you leave are recorded as assumptions; **Go on with all N that do not block** (or **Go on with the one that does not block**) moves the non-blocking ones on. Press **Start building**.

Planned items wait for your approval, so you must come back and approve them, or nothing happens.

## After Start building

- **Approve the planned items.** A card offers **Approve all** and **Look at them first**. One approval covers all of them.
- **Setup cards.** A first project may ask a few setup questions, such as effort or breaks between orchestrators. You can leave them alone. None of them stops the build.
- **End of an epic.** A card says the epic is finished, names the next one and, for a Unity game, where the built game is. Before you press anything, write under **What did you learn?**. It shapes the next epic.
- **Change the plan.** Write the change in one sentence and use **Change the plan**. The answer says what changed, what it left alone and what it costs. Read the cost. If the plan is refused, press **Ask it to fix these**. A card then lists the work that rests on the changed text. **Hold and plan again** cancels the waiting work so it is planned anew; work already running goes on. **Leave them** keeps the old text.
- **A document you changed by hand.** A card shows the first changed line. **Take the change in** makes your edit the approved text. **Put the approved one back** undoes it. If the plan checks find fault with the text, such as a line past its limit, the card says so. You can still take it in; the next change to the plan has to put it right.
- **Before the release.** After the last epic, each open task, risk and assumption is asked again as "Before the release: ...". Most of them take a yes.

## Limits

- **Spend limit** is on the Plan tab. It is empty, meaning no limit, until you set one.
- A Claude usage limit pauses the work. AOS carries on by itself after the reset.

## If something goes wrong

- **Create project stays grey.** The name or the folder has not passed the check. Fix the field the check names.
- **Ask it to fix these.** The plan was refused for its size or a long line. Press it; it takes about a minute.
- **A card says work is out of date.** A change left waiting work behind. The card says why each item is listed. **Cancel ... and plan it again** cancels the items of one epic, which the card names, and plans that epic from the new text; the others stay queued. **Ask the orchestrator to check them** asks in its chat and cancels nothing. **Leave them** keeps the items as they are.
- **Launch fails.** Press **Try again** to repeat the step. **Do it by hand** means you have done the failed step yourself, or want to go on without it.
- **An epic could not be planned again.** Press **Try again**, or **Leave it**.
