The script used for exporting the chats is **exporter_incremental_nopj.py**
Uncommenting out line 250 #process_all_projects(page)
 it shoul also download the projects

NOTES:
1) first, you should scroll the sidebar down until it reaches the very end of all the chats. I could not find a way to do that automatically
2) this is valid also for projects, it only saves the list of visible ones on the sidebar
3) the saved .html will not load. You need to read them in a browser with Javascript disabled
e.g. Firefox about:config:
Open Firefox.
Type about:config in the address bar and press Enter.
Accept the warning if prompted.
Search for javascript.enabled.
Double-click the entry to toggle its value to false.
Refresh your browser or open the HTML file.
4) the one chat in the grant proposals project was saved instead manually with Google Chrome "save page". This is a totally working file and can be opened as is. It rests to investigate what the differences between a properly working and a non-working html are.