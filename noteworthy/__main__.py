from . import Engine, ParagraphBlock

app=Engine()
folder=app.create_notebook("Learning")
note=app.create_note("Linux basics",[ParagraphBlock("a","File permissions and shell commands")],folder.id)
app.attach_tag(note.id,"Linux")
app.save(note.id,[ParagraphBlock("a","File permissions, chmod and shell commands")])
for result in app.search("linux permissions"):
    print(result.title, result.score)
print("Versions:",len(app.versions(note.id)))
