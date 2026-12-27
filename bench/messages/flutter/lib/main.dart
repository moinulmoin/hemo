import 'dart:convert';
import 'dart:io' show Platform;
import 'dart:math' as math;

import 'package:flutter/gestures.dart' show GestureBinding, PointerScrollEvent;
import 'package:flutter/rendering.dart' show SliverLayoutDimensions, TextPainter;
import 'package:material_ui/material_ui.dart';

import 'dataset.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  final data = MessagesData.parse(messagesDatasetJson);
  runApp(MessagesApp(data: data));
}

Color _hex(String value) => Color(0xFF000000 | int.parse(value.substring(1), radix: 16));

class Palette {
  final Color bg = const Color(0xFF111318);
  final Color rail = const Color(0xFF171A21);
  final Color surface = const Color(0xFF1E222B);
  final Color line = const Color(0xFF282D3A);
  final Color incoming = const Color(0xFF232834);
  final Color outgoing = const Color(0xFF2563EB);
  final Color ink = const Color(0xFFF1F3F7);
  final Color muted = const Color(0xFF8D96A8);
  final Color accent = const Color(0xFF3B82F6);
  final Color selected = const Color(0xFF232A3B);
  final Color outgoingMeta = const Color(0xFFDBEAFE);
  final Color white = const Color(0xFFFFFFFF);

  const Palette();
}

class Rules {
  final int fromMeModulo;
  final List<String> groupAuthors;
  final Map<int, String> directAuthors;
  final int longThreshold;
  final int longStepMinutes;
  final int shortStepMinutes;
  final int previewGraphemes;
  final int sendPreviewGraphemes;
  final int firstSentId;
  final double rowBase;
  final double rowLine;
  final double glyphWidth;
  final double bubbleInnerMax;

  const Rules({
    required this.fromMeModulo,
    required this.groupAuthors,
    required this.directAuthors,
    required this.longThreshold,
    required this.longStepMinutes,
    required this.shortStepMinutes,
    required this.previewGraphemes,
    required this.sendPreviewGraphemes,
    required this.firstSentId,
    required this.rowBase,
    required this.rowLine,
    required this.glyphWidth,
    required this.bubbleInnerMax,
  });

  factory Rules.fromJson(Map<String, dynamic> json) {
    final direct = <int, String>{};
    (json['directAuthors'] as Map<String, dynamic>).forEach((key, value) {
      direct[int.parse(key)] = value as String;
    });
    return Rules(
      fromMeModulo: json['fromMeModulo'] as int,
      groupAuthors: (json['groupAuthors'] as List).cast<String>(),
      directAuthors: direct,
      longThreshold: json['longThreshold'] as int,
      longStepMinutes: json['longStepMinutes'] as int,
      shortStepMinutes: json['shortStepMinutes'] as int,
      previewGraphemes: json['previewGraphemes'] as int,
      sendPreviewGraphemes: json['sendPreviewGraphemes'] as int,
      firstSentId: json['firstSentId'] as int,
      rowBase: (json['rowBase'] as num).toDouble(),
      rowLine: (json['rowLine'] as num).toDouble(),
      glyphWidth: (json['glyphWidth'] as num).toDouble(),
      bubbleInnerMax: (json['bubbleInnerMax'] as num).toDouble(),
    );
  }
}

String _pad2(int n) => n < 10 ? '0$n' : '$n';

String previewOf(String text, int maxGraphemes) {
  final chars = text.characters;
  if (chars.length <= maxGraphemes) return text;
  return '${chars.take(maxGraphemes)}…';
}

String msgTime(int i, int total, int endH, int endM, Rules rules) {
  final endMin = endH * 60 + endM;
  final step = total > rules.longThreshold ? rules.longStepMinutes : rules.shortStepMinutes;
  final back = (total - 1 - i) * step;
  final mins = (endMin + 1440 - (back % 1440)) % 1440;
  return '${_pad2(mins ~/ 60)}:${_pad2(mins % 60)}';
}

class MsgData {
  final int id;
  final bool fromMe;
  final String author;
  final String time;
  final String body;

  const MsgData(this.id, this.fromMe, this.author, this.time, this.body);
}

class ChatData {
  final int id;
  final String name;
  final String initials;
  final Color accent;
  int unread;
  String time;
  int count;
  String preview;
  final int endH;
  final int endM;
  final List<String> lines;
  String draft = '';
  int clockMin = 0;
  ChatView? view;

  ChatData({
    required this.id,
    required this.name,
    required this.initials,
    required this.accent,
    required this.unread,
    required this.time,
    required this.count,
    required this.preview,
    required this.endH,
    required this.endM,
    required this.lines,
  });
}

class MessagesData {
  final Rules rules;
  final List<ChatData> chats;

  MessagesData({required this.rules, required this.chats});

  factory MessagesData.parse(String source) {
    final root = jsonDecode(source) as Map<String, dynamic>;
    final rules = Rules.fromJson(root['rules'] as Map<String, dynamic>);
    final chats = <ChatData>[];
    for (final raw in root['chats'] as List) {
      final json = raw as Map<String, dynamic>;
      final end = (json['end'] as List).cast<num>();
      chats.add(ChatData(
        id: json['id'] as int,
        name: json['name'] as String,
        initials: json['initials'] as String,
        accent: _hex(json['accent'] as String),
        unread: json['unread'] as int,
        time: json['time'] as String,
        count: json['count'] as int,
        preview: json['preview'] as String,
        endH: end[0].toInt(),
        endM: end[1].toInt(),
        lines: (json['lines'] as List).cast<String>(),
      ));
    }
    return MessagesData(rules: rules, chats: chats);
  }

  /// Exact height of one message row laid out by ListView at [rowWidth]:
  /// 4+4 row padding + 9+9 bubble padding + 14 meta + 3 gap + measured text.
  double measureRowH(String body, double rowWidth) {
    final bubbleW = math.min(480.0, math.max(1.0, rowWidth));
    final textW = math.max(1.0, bubbleW - 28.0);
    final tp = TextPainter(
      text: TextSpan(
        text: body,
        style: const TextStyle(fontSize: 14.0, height: 20.0 / 14.0),
      ),
      textDirection: TextDirection.ltr,
      maxLines: null,
    )..layout(maxWidth: textW);
    final h = 43.0 + tp.height;
    tp.dispose();
    return h;
  }

  String authorFor(ChatData chat, int i, bool fromMe) {
    if (fromMe) return 'You';
    final direct = rules.directAuthors[chat.id];
    if (direct != null) return direct;
    return rules.groupAuthors[(i ~/ 2) % rules.groupAuthors.length];
  }
}

/// Per-chat messages plus cached row heights for the reversed ListView.
/// Index 0 is the newest message (bottom of the list); the list opens at
/// offset 0, which is the latest message, with no height estimates.
class ChatView {
  final MessagesData data;
  final ChatData chat;
  late List<MsgData> msgs;
  final Map<String, double> _extents = {};

  ChatView(this.data, this.chat) {
    _load();
  }

  void _load() {
    final rules = data.rules;
    final step = chat.count > rules.longThreshold ? rules.longStepMinutes : rules.shortStepMinutes;
    final endMin = chat.endH * 60 + chat.endM;
    final built = <MsgData>[];
    for (var i = 0; i < chat.count; i++) {
      final fromMe = i % rules.fromMeModulo == 0;
      final author = data.authorFor(chat, i, fromMe);
      final back = (chat.count - 1 - i) * step;
      final mins = ((endMin + 1440 - (back % 1440)) % 1440 + 1440) % 1440;
      final body = chat.lines[i % chat.lines.length];
      built.add(MsgData(i + 1, fromMe, author, '${_pad2(mins ~/ 60)}:${_pad2(mins % 60)}', body));
    }
    msgs = built;
  }

  int get len => msgs.length;

  MsgData msgAt(int index) => msgs[len - 1 - index];

  double extentFor(int index, double rowWidth) {
    final m = msgAt(index);
    final key = '${m.id}@${rowWidth.toStringAsFixed(1)}';
    final cached = _extents[key];
    if (cached != null) return cached;
    final h = data.measureRowH(m.body, rowWidth);
    _extents[key] = h;
    return h;
  }

  /// Row at the top of the viewport for a reverse list at [offset] from the
  /// bottom: the first row whose top edge reaches the viewport top, plus how
  /// far below the viewport top that edge sits.
  ({int row, double within}) anchorAt(double offset, double viewH, double rowWidth) {
    var cum = 0.0;
    final top = offset + viewH;
    for (var j = 0; j < len; j++) {
      cum += extentFor(j, rowWidth);
      if (cum >= top) return (row: j, within: cum - top);
    }
    return (row: math.max(0, len - 1), within: 0.0);
  }

  double offsetForAnchor(int row, double within, double viewH, double rowWidth) {
    var cum = 0.0;
    for (var k = 0; k <= row && k < len; k++) {
      cum += extentFor(k, rowWidth);
    }
    return cum - within - viewH;
  }

  void push(MsgData m) {
    msgs.add(m);
  }
}

class _MessagesScrollBehavior extends MaterialScrollBehavior {
  const _MessagesScrollBehavior();

  @override
  Widget buildScrollbar(BuildContext context, Widget child, ScrollableDetails details) => child;

  @override
  Widget buildOverscrollIndicator(BuildContext context, Widget child, ScrollableDetails details) => child;
}

class MessagesApp extends StatelessWidget {
  final MessagesData data;

  const MessagesApp({super.key, required this.data});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Messages',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        brightness: Brightness.dark,
        scaffoldBackgroundColor: const Palette().bg,
      ),
      scrollBehavior: const _MessagesScrollBehavior(),
      home: MessagesHome(data: data),
    );
  }
}

class MessagesHome extends StatefulWidget {
  final MessagesData data;

  const MessagesHome({super.key, required this.data});

  @override
  State<MessagesHome> createState() => _MessagesHomeState();
}

class _MessagesHomeState extends State<MessagesHome> {
  late final MessagesData data = widget.data;
  final Palette p = const Palette();
  final TextEditingController _search = TextEditingController();
  final TextEditingController _composer = TextEditingController();
  final ScrollController _scroll = ScrollController(keepScrollOffset: false);
  List<bool> _matched = [];
  int _matchCount = 0;
  int _current = 0;
  bool _browsing = false;
  double _viewH = 474.0;
  double _threadW = 599.0;
  int _nextMsgId = 20000;

  double get _rowW => math.max(1.0, _threadW - 32.0);

  @override
  void initState() {
    super.initState();
    _nextMsgId = data.rules.firstSentId;
    _ensureLoaded(data.chats[0]);
    _refilter();
  }

  @override
  void dispose() {
    _search.dispose();
    _composer.dispose();
    _scroll.dispose();
    super.dispose();
  }

  double _headerH(bool wide) => (wide ? 12.0 : 30.0) + 40.0 + 12.0;

  double _timelineH(double winH, bool wide) {
    final h = winH - _headerH(wide) - 60.0 - 2.0;
    return h < 120.0 ? 120.0 : h;
  }

  void _ensureLoaded(ChatData chat) {
    chat.view ??= ChatView(data, chat);
  }

  ChatView? get _view => data.chats[_current].view;

  bool _chatMatches(ChatData chat, String query) {
    final q = query.trim().toLowerCase();
    if (q.isEmpty) return true;
    if (chat.name.toLowerCase().contains(q)) return true;
    if (chat.preview.toLowerCase().contains(q)) return true;
    final view = chat.view;
    if (view != null) {
      for (final m in view.msgs) {
        if (m.body.toLowerCase().contains(q)) return true;
      }
    }
    return false;
  }

  void _refilter() {
    _matched = [for (final c in data.chats) _chatMatches(c, _search.text)];
    _matchCount = _matched.where((hit) => hit).length;
  }

  void _openChat(int index) {
    if (index < 0 || index >= data.chats.length) return;
    final chat = data.chats[index];
    if (_current != index) {
      _current = index;
      _composer.text = chat.draft;
    }
    chat.unread = 0;
    _ensureLoaded(chat);
    _browsing = false;
    setState(() {});
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted || !_scroll.hasClients) return;
      _scroll.jumpTo(0);
    });
  }

  void _send() {
    final text = _composer.text.trim();
    if (text.isEmpty) return;
    final chat = data.chats[_current];
    _ensureLoaded(chat);
    final view = chat.view!;
    final rules = data.rules;
    if (chat.clockMin == 0) chat.clockMin = chat.endH * 60 + chat.endM;
    chat.clockMin = (chat.clockMin + 1) % 1440;
    final time = '${_pad2(chat.clockMin ~/ 60)}:${_pad2(chat.clockMin % 60)}';
    _nextMsgId += 1;
    view.push(MsgData(_nextMsgId, true, 'You', time, text));
    chat.count = view.len;
    chat.time = time;
    chat.preview = previewOf(text, rules.sendPreviewGraphemes);
    chat.draft = '';
    _composer.clear();
    _refilter();
    setState(() {});
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted || !_scroll.hasClients) return;
      _scroll.jumpTo(0);
    });
  }

  // The sliver estimates the scroll extent from the rows built so far, so
  // jumping to maxScrollExtent once can stop short of the oldest message.
  // Repeat until the extent stops growing and the offset reaches it.
  void _jumpTop({int tries = 16, double lastMax = -1}) {
    if (!mounted || !_scroll.hasClients) return;
    final pos = _scroll.position;
    final max = pos.maxScrollExtent;
    if ((pos.pixels - max).abs() > 0.5) _scroll.jumpTo(max);
    final settled = (max - lastMax).abs() < 0.5 && (pos.pixels - max).abs() <= 0.5;
    if (!settled && tries > 0) {
      WidgetsBinding.instance.addPostFrameCallback(
        (_) => _jumpTop(tries: tries - 1, lastMax: max),
      );
    }
  }

  void _jumpLatest() {
    if (!_scroll.hasClients) return;
    _scroll.jumpTo(0);
  }

  void _jumpExact(double target, {int tries = 10}) {
    if (!mounted || !_scroll.hasClients) return;
    final max = _scroll.position.maxScrollExtent;
    final clamped = target.clamp(0.0, max).toDouble();
    if ((_scroll.offset - clamped).abs() > 0.5) _scroll.jumpTo(clamped);
    if (tries > 0 && max < target - 0.5) {
      WidgetsBinding.instance.addPostFrameCallback(
        (_) => _jumpExact(target, tries: tries - 1),
      );
    }
  }

  void _syncLayout(double winW, double winH, bool wide) {
    final viewH = _timelineH(winH, wide);
    final threadW = wide ? winW - 301.0 : winW;
    final heightChanged = (viewH - _viewH).abs() > 0.001;
    final widthChanged = (threadW - _threadW).abs() > 0.001;
    if (!heightChanged && !widthChanged) return;
    final oldViewH = _viewH;
    final oldThreadW = _threadW;
    final view = _view;
    var atTail = true;
    var haveAnchor = false;
    var anchorRow = 0;
    var anchorWithin = 0.0;
    var oldOffset = 0.0;
    if (_scroll.hasClients && view != null && view.len > 0) {
      oldOffset = _scroll.offset;
      atTail = oldOffset <= 0.5;
      if (!atTail) {
        final a = view.anchorAt(oldOffset, oldViewH, math.max(1.0, oldThreadW - 32.0));
        anchorRow = a.row;
        anchorWithin = a.within;
        haveAnchor = true;
      }
    }
    _viewH = viewH;
    _threadW = threadW;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted || !_scroll.hasClients || view == null) return;
      final maxExtent = _scroll.position.maxScrollExtent;
      double target;
      if (atTail) {
        target = 0.0;
      } else if (widthChanged && haveAnchor) {
        target = view.offsetForAnchor(anchorRow, anchorWithin, _viewH, _rowW);
      } else if (heightChanged) {
        target = oldOffset + (oldViewH - _viewH);
      } else {
        target = oldOffset;
      }
      _jumpExact(target.clamp(0.0, maxExtent).toDouble());
    });
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: p.bg,
      body: LayoutBuilder(
        builder: (context, constraints) {
          final winW = constraints.maxWidth;
          final winH = constraints.maxHeight;
          final wide = winW >= 600;
          _syncLayout(winW, winH, wide);
          final Widget content;
          if (wide) {
            content = Row(
              children: [
                SizedBox(width: 300, child: _buildSidebar(wide: true)),
                Container(width: 1, color: p.line),
                Expanded(child: _buildThread(wide: true)),
              ],
            );
          } else if (_browsing) {
            content = _buildSidebar(wide: false);
          } else {
            content = _buildThread(wide: false);
          }
          return GestureDetector(
            behavior: HitTestBehavior.translucent,
            onTap: () => FocusManager.instance.primaryFocus?.unfocus(),
            child: PopScope(
            canPop: wide || (_browsing && _search.text.isEmpty),
            onPopInvokedWithResult: (didPop, _) {
              if (didPop) return;
              if (!wide && !_browsing) {
                setState(() => _browsing = true);
              } else if (!wide && _browsing && _search.text.isNotEmpty) {
                _search.clear();
                setState(_refilter);
              }
            },
            child: content,
          ),
          );
        },
      ),
    );
  }

  Widget _buildSidebar({required bool wide}) {
    final matches = <int>[];
    for (var i = 0; i < data.chats.length; i++) {
      if (_matched[i]) matches.add(i);
    }
    final topPad = Platform.isMacOS ? 30.0 : 14.0;
    return Container(
      color: p.rail,
      padding: EdgeInsets.only(top: topPad, left: 12, right: 12, bottom: 12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          SizedBox(
            height: 34,
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.center,
              children: [
                Expanded(
                  child: Text(
                    'Messages',
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(color: p.ink, fontSize: 24, fontWeight: FontWeight.w700, height: 1.0),
                  ),
                ),
                Text(
                  '${data.chats.length}',
                  style: TextStyle(color: p.muted, fontSize: 12, fontWeight: FontWeight.w500, height: 1.0),
                ),
              ],
            ),
          ),
          const SizedBox(height: 10),
          Container(
            height: 38,
            alignment: Alignment.centerLeft,
            padding: const EdgeInsets.symmetric(horizontal: 12),
            decoration: BoxDecoration(
              color: p.surface,
              borderRadius: BorderRadius.circular(10),
              border: Border.all(color: p.line, width: 1),
            ),
            child: SizedBox(
              width: double.infinity,
              child: TextField(
                controller: _search,
                onChanged: (_) => setState(_refilter),
                style: TextStyle(color: p.ink, fontSize: 14, height: 1.0),
                cursorColor: p.accent,
                cursorWidth: 1.5,
                decoration: InputDecoration(
                  isCollapsed: true,
                  border: InputBorder.none,
                  hintText: 'Search chats',
                  hintStyle: TextStyle(color: p.muted, fontSize: 14),
                  contentPadding: EdgeInsets.zero,
                ),
              ),
            ),
          ),
          const SizedBox(height: 10),
          Expanded(
            child: _matchCount == 0
                ? Padding(
                    padding: const EdgeInsets.all(16),
                    child: Align(
                      alignment: Alignment.topLeft,
                      child: Text(
                        'No matching chats',
                        style: TextStyle(color: p.muted, fontSize: 14, height: 20 / 14),
                      ),
                    ),
                  )
                : ListView.separated(
                    padding: EdgeInsets.zero,
                    physics: const ClampingScrollPhysics(),
                    itemCount: matches.length,
                    separatorBuilder: (_, __) => const SizedBox(height: 4),
                    itemBuilder: (context, index) {
                      final i = matches[index];
                      return _buildChatRow(data.chats[i], i, selected: wide && i == _current);
                    },
                  ),
          ),
        ],
      ),
    );
  }

  Widget _buildChatRow(ChatData chat, int index, {required bool selected}) {
    return GestureDetector(
      behavior: HitTestBehavior.opaque,
      onTap: () => _openChat(index),
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
        decoration: BoxDecoration(
          color: selected ? p.selected : Colors.transparent,
          borderRadius: BorderRadius.circular(10),
        ),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.center,
          children: [
            Container(
              width: 38,
              height: 38,
              alignment: Alignment.center,
              decoration: BoxDecoration(color: chat.accent, shape: BoxShape.circle),
              child: Text(
                chat.initials,
                style: TextStyle(color: p.white, fontSize: 13, fontWeight: FontWeight.w700, height: 1.0),
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Row(
                    children: [
                      Expanded(
                        child: Text(
                          chat.name,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: TextStyle(color: p.ink, fontSize: 14, fontWeight: FontWeight.w600, height: 20 / 14),
                        ),
                      ),
                      const SizedBox(width: 6),
                      Text(
                        chat.time,
                        style: TextStyle(color: p.muted, fontSize: 11, height: 16 / 11),
                      ),
                    ],
                  ),
                  const SizedBox(height: 2),
                  Row(
                    crossAxisAlignment: CrossAxisAlignment.center,
                    children: [
                      Expanded(
                        child: Text(
                          chat.preview,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: TextStyle(color: p.muted, fontSize: 12, height: 17 / 12),
                        ),
                      ),
                      if (chat.unread > 0) ...[
                        const SizedBox(width: 6),
                        Container(
                          width: 18,
                          height: 18,
                          alignment: Alignment.center,
                          decoration: BoxDecoration(color: p.accent, shape: BoxShape.circle),
                          child: Text(
                            '${chat.unread}',
                            style: TextStyle(color: p.white, fontSize: 11, fontWeight: FontWeight.w700, height: 1.0),
                          ),
                        ),
                      ],
                    ],
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildThread({required bool wide}) {
    final chat = data.chats[_current];
    final headerHeight = _headerH(wide);
    final topPad = wide ? 12.0 : 30.0;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Container(
          height: headerHeight,
          color: p.rail,
          padding: EdgeInsets.only(top: topPad, left: 16, right: 16, bottom: 12),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.center,
            children: [
              if (!wide) ...[
                GestureDetector(
                  behavior: HitTestBehavior.opaque,
                  onTap: () => setState(() => _browsing = true),
                  child: Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 6),
                    child: Text(
                      '‹ Chats',
                      style: TextStyle(color: p.accent, fontSize: 14, fontWeight: FontWeight.w600),
                    ),
                  ),
                ),
                const SizedBox(width: 10),
              ],
              Container(
                width: 34,
                height: 34,
                alignment: Alignment.center,
                decoration: BoxDecoration(color: chat.accent, shape: BoxShape.circle),
                child: Text(
                  chat.initials,
                  style: TextStyle(color: p.white, fontSize: 12, fontWeight: FontWeight.w700, height: 1.0),
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: Column(
                  mainAxisAlignment: MainAxisAlignment.center,
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      chat.name,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(color: p.ink, fontSize: 16, fontWeight: FontWeight.w600, height: 22 / 16),
                    ),
                    Text(
                      chat.count == 1 ? '1 message' : '${chat.count} messages',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(color: p.muted, fontSize: 12, height: 17 / 12),
                    ),
                  ],
                ),
              ),
              const SizedBox(width: 10),
              _jumpButton('Top', 46, _jumpTop),
              const SizedBox(width: 10),
              _jumpButton('Latest', 58, _jumpLatest),
            ],
          ),
        ),
        Container(height: 1, color: p.line),
        Expanded(child: _buildTimeline(chat)),
        Container(height: 1, color: p.line),
        _buildComposer(chat),
      ],
    );
  }

  Widget _buildTimeline(ChatData chat) {
    final view = chat.view;
    if (view == null) return Container(color: p.bg);
    return Container(
      color: p.bg,
      padding: const EdgeInsets.symmetric(horizontal: 16),
      child: Listener(
        onPointerSignal: (event) {
          if (event is PointerScrollEvent) {
            GestureBinding.instance.pointerSignalResolver.register(event, (e) {
              final pe = e as PointerScrollEvent;
              if (!_scroll.hasClients) return;
              final dy = pe.scrollDelta.dy;
              final dir = dy > 0 ? -1.0 : (dy < 0 ? 1.0 : 0.0);
              if (dir == 0.0) return;
              final maxExtent = _scroll.position.maxScrollExtent;
              final target = (_scroll.offset + dir * 200.0).clamp(0.0, maxExtent).toDouble();
              _scroll.jumpTo(target);
            });
          }
        },
        child: ListView.builder(
          controller: _scroll,
          reverse: true,
          physics: const NeverScrollableScrollPhysics(),
          itemCount: view.len,
          itemExtentBuilder: (int index, SliverLayoutDimensions dimensions) =>
              view.extentFor(index, dimensions.crossAxisExtent),
          itemBuilder: (context, index) => _buildMessageRow(view.msgAt(index)),
        ),
      ),
    );
  }

  Widget _jumpButton(String label, double width, VoidCallback onTap) {
    return GestureDetector(
      behavior: HitTestBehavior.opaque,
      onTap: onTap,
      child: Container(
        width: width,
        height: 30,
        alignment: Alignment.center,
        decoration: BoxDecoration(color: p.surface, borderRadius: BorderRadius.circular(8)),
        child: Text(
          label,
          style: TextStyle(color: p.muted, fontSize: 12, fontWeight: FontWeight.w500, height: 1.0),
        ),
      ),
    );
  }

  Widget _buildMessageRow(MsgData m) {
    final bubbleColor = m.fromMe ? p.outgoing : p.incoming;
    return Semantics(
      container: true,
      label: '${m.author}: ${m.body}',
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 4),
        child: Row(
          mainAxisAlignment: m.fromMe ? MainAxisAlignment.end : MainAxisAlignment.start,
          children: [
            Flexible(
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 480),
                child: Container(
                  padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 9),
                  decoration: BoxDecoration(
                    color: bubbleColor,
                    borderRadius: BorderRadius.circular(16),
                  ),
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        mainAxisSize: MainAxisSize.min,
                        crossAxisAlignment: CrossAxisAlignment.center,
                        children: [
                          if (!m.fromMe) ...[
                            Text(
                              m.author,
                              style: TextStyle(
                                color: p.accent,
                                fontSize: 11,
                                fontWeight: FontWeight.w600,
                                height: 14 / 11,
                              ),
                            ),
                            const SizedBox(width: 10),
                          ],
                          Text(
                            m.time,
                            style: TextStyle(
                              color: m.fromMe ? p.outgoingMeta.withValues(alpha: 0.85) : p.muted,
                              fontSize: 10,
                              height: 14 / 10,
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 3),
                      Text(
                        m.body,
                        style: TextStyle(
                          color: m.fromMe ? p.white : p.ink,
                          fontSize: 14,
                          height: 20 / 14,
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildComposer(ChatData chat) {
    return Container(
      height: 60,
      color: p.rail,
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.center,
        children: [
          Expanded(
            child: Container(
              height: 40,
              alignment: Alignment.centerLeft,
              padding: const EdgeInsets.symmetric(horizontal: 16),
              decoration: BoxDecoration(
                color: p.surface,
                borderRadius: BorderRadius.circular(20),
                border: Border.all(color: p.line, width: 1),
              ),
              child: SizedBox(
                width: double.infinity,
                child: TextField(
                  controller: _composer,
                  onChanged: (value) => chat.draft = value,
                  onSubmitted: (_) => _send(),
                  onEditingComplete: () {},
                  onTapOutside: (_) {},
                  textInputAction: TextInputAction.send,
                  style: TextStyle(color: p.ink, fontSize: 14),
                  cursorColor: p.accent,
                  cursorWidth: 1.5,
                  decoration: InputDecoration(
                    isCollapsed: true,
                    border: InputBorder.none,
                    hintText: 'Message ${chat.name}',
                    hintStyle: TextStyle(color: p.muted, fontSize: 14),
                    contentPadding: EdgeInsets.zero,
                  ),
                ),
              ),
            ),
          ),
          const SizedBox(width: 10),
          GestureDetector(
            behavior: HitTestBehavior.opaque,
            onTap: _send,
            child: Container(
              width: 72,
              height: 40,
              alignment: Alignment.center,
              decoration: BoxDecoration(color: p.accent, borderRadius: BorderRadius.circular(20)),
              child: Text(
                'Send',
                style: TextStyle(color: p.white, fontSize: 14, fontWeight: FontWeight.w600, height: 1.0),
              ),
            ),
          ),
        ],
      ),
    );
  }
}
