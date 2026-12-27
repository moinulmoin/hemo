import 'dart:convert';
import 'dart:io' show Platform;
import 'dart:math' as math;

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
  final Map<String, int> _unitCache = {};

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

  int textUnits(String body) {
    final cached = _unitCache[body];
    if (cached != null) return cached;
    var units = 0;
    for (final g in body.characters) {
      units += utf8.encode(g).length >= 3 ? 2 : 1;
    }
    _unitCache[body] = units;
    return units;
  }

  double wrapWidth(double winW, bool wide) {
    final threadW = wide ? winW - 301.0 : winW;
    final inner = threadW - 60.0;
    if (inner < 80.0) return 80.0;
    if (inner > rules.bubbleInnerMax) return rules.bubbleInnerMax;
    return inner;
  }

  int lineCount(int units, double wrapW) {
    final per = (wrapW / rules.glyphWidth).floor();
    if (per <= 0) return 1;
    if (units <= per) return 1;
    return (units + per - 1) ~/ per;
  }

  double estimateRowH(String body, double wrapW) {
    return rules.rowBase + rules.rowLine * lineCount(textUnits(body), wrapW).toDouble();
  }

  String authorFor(ChatData chat, int i, bool fromMe) {
    if (fromMe) return 'You';
    final direct = rules.directAuthors[chat.id];
    if (direct != null) return direct;
    return rules.groupAuthors[(i ~/ 2) % rules.groupAuthors.length];
  }
}

/// Fenwick tree of row heights in logical pixels, mirroring ui.VList's Rows.
class Fenwick {
  late List<double> _t;
  int _cap;
  int n;

  Fenwick(List<double> heights)
      : _cap = 16,
        n = heights.length {
    while (_cap < heights.length + 8) {
      _cap *= 2;
    }
    _t = List<double>.filled(_cap + 1, 0.0);
    for (var i = 0; i < heights.length; i++) {
      _add(i, heights[i]);
    }
  }

  void _add(int i, double d) {
    for (var k = i + 1; k <= _cap; k += k & -k) {
      _t[k] += d;
    }
  }

  void _grow(int i) {
    if (i < _cap) return;
    var cap = _cap;
    while (cap <= i) {
      cap *= 2;
    }
    final next = List<double>.filled(cap + 1, 0.0);
    for (var k = 1; k <= _cap; k++) {
      next[k] = _t[k];
    }
    _cap = cap;
    _t = next;
  }

  void push(double h) {
    _grow(n);
    _add(n, h);
    n += 1;
  }

  double top(int i) {
    var s = 0.0;
    for (var k = i; k > 0; k -= k & -k) {
      s += _t[k];
    }
    return s;
  }

  double total() => top(n);

  bool setAt(int i, double h) {
    final old = top(i + 1) - top(i);
    if ((old - h).abs() < 0.005) return false;
    _add(i, h - old);
    return true;
  }

  ({int row, double top}) seek(double y) {
    var idx = 0;
    var sum = 0.0;
    var bit = 1;
    while (bit * 2 <= _cap) {
      bit *= 2;
    }
    for (; bit > 0; bit >>= 1) {
      final next = idx + bit;
      if (next <= _cap && sum + _t[next] <= y) {
        idx = next;
        sum += _t[next];
      }
    }
    if (idx >= n) idx = n - 1;
    if (idx < 0) idx = 0;
    return (row: idx, top: sum);
  }
}

class ChatView {
  final MessagesData data;
  final ChatData chat;
  late List<MsgData> msgs;
  late List<double> heights;
  late Fenwick rows;
  int anchorRow = 0;
  double anchorWithin = 0.0;
  double wrapW;
  double viewH;

  ChatView(this.data, this.chat, this.viewH, this.wrapW) {
    _load();
  }

  void _load() {
    final rules = data.rules;
    final step = chat.count > rules.longThreshold ? rules.longStepMinutes : rules.shortStepMinutes;
    final endMin = chat.endH * 60 + chat.endM;
    final built = <MsgData>[];
    final hs = <double>[];
    for (var i = 0; i < chat.count; i++) {
      final fromMe = i % rules.fromMeModulo == 0;
      final author = data.authorFor(chat, i, fromMe);
      final back = (chat.count - 1 - i) * step;
      final mins = ((endMin + 1440 - (back % 1440)) % 1440 + 1440) % 1440;
      final body = chat.lines[i % chat.lines.length];
      built.add(MsgData(i + 1, fromMe, author, '${_pad2(mins ~/ 60)}:${_pad2(mins % 60)}', body));
      hs.add(data.estimateRowH(body, wrapW));
    }
    msgs = built;
    heights = hs;
    rows = Fenwick(hs);
    scrollTo(rows.total());
  }

  int get len => msgs.length;

  double get offset => rows.top(anchorRow) + anchorWithin;

  double get maxOffset {
    final most = rows.total() - viewH;
    return most < 0 ? 0 : most;
  }

  bool get atTail => len > 0 && offset + viewH >= rows.total() - 0.5;

  void scrollTo(double y) {
    if (len == 0) {
      anchorRow = 0;
      anchorWithin = 0;
      return;
    }
    final clamped = y > maxOffset ? maxOffset : (y < 0 ? 0.0 : y);
    final s = rows.seek(clamped);
    anchorRow = s.row;
    anchorWithin = clamped - s.top;
  }

  bool resizeRow(int i, double h) {
    final changed = rows.setAt(i, h);
    if (changed) {
      heights[i] = h;
      final shrunkAnchor = i == anchorRow && anchorWithin >= h;
      if (shrunkAnchor || offset > maxOffset) scrollTo(offset);
    }
    return changed;
  }

  void push(MsgData m, double estH) {
    msgs.add(m);
    heights.add(estH);
    rows.push(estH);
    scrollTo(rows.total());
  }

  void reflow(double newWrapW, double newViewH) {
    final tail = len == 0 || offset + viewH >= rows.total() - 0.5;
    final anchor = anchorRow;
    final within = anchorWithin;
    wrapW = newWrapW;
    viewH = newViewH;
    if (len == 0) return;
    final hs = List<double>.generate(len, (i) => data.estimateRowH(msgs[i].body, wrapW));
    heights = hs;
    rows = Fenwick(hs);
    scrollTo(rows.total());
    if (!tail) scrollTo(rows.top(anchor) + within);
  }

  void retune(double newViewH) {
    final tail = len > 0 && offset + viewH >= rows.total() - 0.5;
    viewH = newViewH;
    if (len == 0) return;
    if (tail) {
      scrollTo(rows.total());
    } else {
      scrollTo(offset);
    }
  }

  ({int first, int end}) shown() {
    if (len == 0) return (first: 0, end: 0);
    final off = offset;
    final first = rows.seek(math.max(0.0, off - 240.0)).row;
    final end = rows.seek(off + viewH + 240.0).row + 1;
    return (first: first, end: math.min(end, len));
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
  final Map<int, GlobalKey> _rowKeys = {};
  List<int> _mounted = [];
  List<bool> _matched = [];
  int _matchCount = 0;
  int _current = 0;
  bool _browsing = false;
  double _viewH = 474.0;
  double _wrapW = 452.0;
  int _nextMsgId = 20000;
  bool _measureScheduled = false;

  @override
  void initState() {
    super.initState();
    _wrapW = data.rules.bubbleInnerMax;
    _nextMsgId = data.rules.firstSentId;
    _ensureLoaded(data.chats[0]);
    _refilter();
    _scroll.addListener(_onScroll);
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) return;
      final view = _view;
      if (view != null) _applyScroll(view);
      _scheduleMeasure();
    });
  }

  @override
  void dispose() {
    _scroll.removeListener(_onScroll);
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
    chat.view ??= ChatView(data, chat, _viewH, _wrapW);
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

  void _onScroll() {
    if (!_scroll.hasClients) return;
    final view = _view;
    if (view == null) return;
    final off = _scroll.offset;
    if ((off - view.offset).abs() > 0.01) {
      view.scrollTo(off);
      setState(() {});
    }
  }

  void _applyScroll(ChatView view) {
    if (!_scroll.hasClients) return;
    final target = view.offset < 0.0
        ? 0.0
        : (view.offset > view.maxOffset ? view.maxOffset : view.offset);
    _scroll.jumpTo(target);
    if ((_scroll.offset - view.offset).abs() > 0.01) view.scrollTo(_scroll.offset);
  }

  void _scheduleMeasure() {
    if (_measureScheduled) return;
    _measureScheduled = true;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      _measureScheduled = false;
      if (!mounted) return;
      final view = _view;
      if (view == null) return;
      var changed = false;
      for (final i in _mounted) {
        if (i >= view.len) continue;
        final key = _rowKeys[i];
        final box = key?.currentContext?.findRenderObject();
        if (box is RenderBox && box.hasSize) {
          if (view.resizeRow(i, box.size.height)) changed = true;
        }
      }
      if (changed) {
        _applyScroll(view);
        setState(() {});
      }
    });
  }

  void _openChat(int index) {
    if (index < 0 || index >= data.chats.length) return;
    final chat = data.chats[index];
    if (_current != index) {
      _current = index;
      _composer.text = chat.draft;
      _rowKeys.clear();
      _mounted = [];
    }
    chat.unread = 0;
    _ensureLoaded(chat);
    _browsing = false;
    setState(() {});
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) return;
      final view = _view;
      if (view != null) _applyScroll(view);
      _scheduleMeasure();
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
    view.push(MsgData(_nextMsgId, true, 'You', time, text), data.estimateRowH(text, view.wrapW));
    chat.count = view.len;
    chat.time = time;
    chat.preview = previewOf(text, rules.sendPreviewGraphemes);
    chat.draft = '';
    _composer.clear();
    _refilter();
    setState(() {});
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) return;
      _applyScroll(view);
      _scheduleMeasure();
    });
  }

  void _jumpTop() {
    final view = _view;
    if (view == null) return;
    view.scrollTo(0);
    setState(() {});
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) return;
      _applyScroll(view);
      _scheduleMeasure();
    });
  }

  void _jumpLatest() {
    final view = _view;
    if (view == null) return;
    view.scrollTo(view.rows.total());
    setState(() {});
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) return;
      _applyScroll(view);
      _scheduleMeasure();
    });
  }

  void _syncLayout(double winW, double winH, bool wide) {
    final viewH = _timelineH(winH, wide);
    final wrapW = data.wrapWidth(winW, wide);
    final heightChanged = (viewH - _viewH).abs() > 0.001;
    final widthChanged = (wrapW - _wrapW).abs() > 0.001;
    if (!heightChanged && !widthChanged) return;
    _viewH = viewH;
    _wrapW = wrapW;
    for (final chat in data.chats) {
      final view = chat.view;
      if (view == null) continue;
      if (widthChanged) {
        view.reflow(wrapW, viewH);
      } else if (heightChanged) {
        view.retune(viewH);
      }
    }
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) return;
      final view = _view;
      if (view != null) _applyScroll(view);
      _scheduleMeasure();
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
          return PopScope(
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
    final visible = view.shown();
    _mounted = [for (var i = visible.first; i < visible.end; i++) i];
    final children = <Widget>[];
    for (final i in _mounted) {
      final key = _rowKeys.putIfAbsent(i, () => GlobalKey());
      children.add(Positioned(
        top: view.rows.top(i),
        left: 0,
        right: 0,
        child: KeyedSubtree(key: key, child: _buildMessageRow(view.msgs[i])),
      ));
    }
    _scheduleMeasure();
    return Container(
      color: p.bg,
      padding: const EdgeInsets.symmetric(horizontal: 16),
      child: SingleChildScrollView(
        controller: _scroll,
        physics: const ClampingScrollPhysics(),
        child: SizedBox(
          height: view.rows.total(),
          child: Stack(children: children),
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
