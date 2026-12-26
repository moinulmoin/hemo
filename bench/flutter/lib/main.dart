import 'dart:convert';
import 'dart:io';

import 'package:material_ui/material_ui.dart';
import 'package:path_provider/path_provider.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  try {
    final portable = Platform.environment['NOTES_PORTABLE_DIR'];
    final dir = portable == null
        ? await getApplicationSupportDirectory()
        : Directory(portable);
    final file = File('${dir.path}/notes.json');
    final notes = await file.exists()
        ? List<String>.from(jsonDecode(await file.readAsString()))
        : List.filled(1000, '');
    if (notes.length != 1000) throw const FormatException();
    runApp(
      MaterialApp(
        debugShowCheckedModeBanner: false,
        theme: ThemeData.dark(),
        home: Notes(file: file, notes: notes),
      ),
    );
  } catch (_) {
    runApp(
      const MaterialApp(
        home: Scaffold(body: Center(child: Text('Load failed'))),
      ),
    );
  }
}

class Notes extends StatefulWidget {
  final File file;
  final List<String> notes;
  const Notes({super.key, required this.file, required this.notes});
  @override
  State<Notes> createState() => _NotesState();
}

class _NotesState extends State<Notes> {
  late final body = TextEditingController(text: widget.notes.first);
  final search = TextEditingController();
  int current = 0, revision = 0;
  String status = 'Ready';
  bool saving = false, list = false;
  String title(int i) {
    final text = widget.notes[i].split('\n').first.trim();
    return text.isEmpty ? 'Note ${(i + 1).toString().padLeft(4, '0')}' : text;
  }

  Future<void> save() async {
    final version = revision;
    setState(() {
      saving = true;
      status = 'Saving';
    });
    try {
      final temp = File('${widget.file.path}.tmp');
      await temp.writeAsString(jsonEncode(widget.notes), flush: true);
      await temp.rename(widget.file.path);
      status = version == revision ? 'Saved' : 'Edited';
    } catch (_) {
      status = 'Save failed';
    }
    if (mounted) setState(() => saving = false);
  }

  @override
  void dispose() {
    body.dispose();
    search.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final wide = MediaQuery.sizeOf(context).width >= 600;
    final query = search.text.toLowerCase();
    final hits = [
      for (int i = 0; i < widget.notes.length; i++)
        if (query.isEmpty ||
            title(i).toLowerCase().contains(query) ||
            widget.notes[i].toLowerCase().contains(query))
          i,
    ];
    final sidebar = Column(
      children: [
        Padding(
          padding: const EdgeInsets.all(12),
          child: TextField(
            controller: search,
            onChanged: (_) => setState(() {}),
            decoration: const InputDecoration(
              hintText: 'Search',
              border: OutlineInputBorder(),
            ),
          ),
        ),
        Expanded(
          child: ListView.builder(
            itemExtent: 48,
            itemCount: hits.length,
            itemBuilder: (_, index) {
              final i = hits[index];
              return ListTile(
                dense: true,
                selected: i == current,
                title: Text(
                  title(i),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
                onTap: () => setState(() {
                  current = i;
                  body.text = widget.notes[i];
                  list = false;
                }),
              );
            },
          ),
        ),
      ],
    );
    final detail = Column(
      children: [
        SizedBox(
          height: 72,
          child: Row(
            children: [
              if (!wide)
                TextButton(
                  onPressed: () => setState(() => list = true),
                  child: const Text('Notes'),
                ),
              Expanded(
                child: Text(
                  title(current),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
              ),
              Text(status),
              const SizedBox(width: 12),
              FilledButton(
                onPressed: saving ? null : save,
                child: const Text('Save'),
              ),
            ],
          ),
        ),
        Expanded(
          child: TextField(
            controller: body,
            maxLines: null,
            expands: true,
            textAlignVertical: TextAlignVertical.top,
            decoration: const InputDecoration(
              labelText: 'Note',
              alignLabelWithHint: true,
              border: OutlineInputBorder(),
            ),
            onChanged: (text) => setState(() {
              widget.notes[current] = text;
              revision++;
              status = 'Edited';
            }),
          ),
        ),
      ],
    );
    return PopScope(
      canPop: wide || list,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop && !wide) setState(() => list = true);
      },
      child: Scaffold(
        body: SafeArea(
          child: Row(
            children: [
              if (wide) SizedBox(width: 280, child: sidebar),
              Expanded(
                child: !wide && list
                    ? sidebar
                    : Padding(
                        padding: const EdgeInsets.fromLTRB(12, 0, 12, 12),
                        child: detail,
                      ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
