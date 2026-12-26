import { useEffect, useMemo, useState } from 'react';
import {
  Alert, BackHandler, FlatList, KeyboardAvoidingView, Platform, Pressable,
  StyleSheet, Text, TextInput, useWindowDimensions, View,
} from 'react-native';
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';
import { openDatabaseSync } from 'expo-sqlite';

const db = openDatabaseSync('notes.db');
db.execSync('CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY, body TEXT NOT NULL)');

function note(id: number, body: string) {
  const title = body.split('\n', 1)[0].trim() || `Note ${String(id).padStart(4, '0')}`;
  return { id, title, body };
}

function load() {
  const notes = Array.from({ length: 1000 }, (_, index) => note(index + 1, ''));
  for (const { id, body } of db.getAllSync<{id: number; body: string}>('SELECT id, body FROM notes')) {
    notes[id - 1] = note(id, body);
  }
  return notes;
}

export default function App() {
  const wide = useWindowDimensions().width >= 600;
  const [notes, setNotes] = useState(load);
  const [current, setCurrent] = useState(0);
  const [showList, setShowList] = useState(false);
  const [query, setQuery] = useState('');
  const [draft, setDraft] = useState(notes[0].body);
  const visible = useMemo(() => {
    const term = query.toLowerCase();
    return term ? notes.filter(n =>
      n.title.toLowerCase().includes(term) || n.body.toLowerCase().includes(term)
    ) : notes;
  }, [notes, query]);

  useEffect(() => {
    if (wide || showList) return;
    const subscription = BackHandler.addEventListener('hardwareBackPress', () => {
      setShowList(true);
      return true;
    });
    return () => subscription.remove();
  }, [wide, showList]);

  function save() {
    const id = current + 1;
    try {
      db.runSync('INSERT OR REPLACE INTO notes (id, body) VALUES (?, ?)', id, draft);
      setNotes(notes.map(n => n.id === id ? note(id, draft) : n));
    } catch {
      Alert.alert('Could not save note');
    }
  }

  return (
    <SafeAreaProvider>
      <SafeAreaView style={styles.screen}>
        <KeyboardAvoidingView style={styles.panes} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
          {(wide || showList) && (
            <View style={wide ? styles.sidebar : styles.pane}>
              <Text style={styles.heading}>Notes</Text>
              <TextInput accessibilityLabel="Search" placeholder="Search" placeholderTextColor="#64748b"
                autoCapitalize="none" autoCorrect={false} value={query} onChangeText={setQuery}
                style={styles.search} />
              <FlatList data={visible} keyExtractor={item => String(item.id)}
                keyboardShouldPersistTaps="handled"
                getItemLayout={(_, index) => ({length: 48, offset: index * 48, index})}
                renderItem={({item}) => (
                  <Pressable accessibilityRole="button" accessibilityLabel={item.title}
                    accessibilityState={{selected: current === item.id - 1}}
                    style={[styles.row, current === item.id - 1 && styles.selected]}
                    onPress={() => {
                      setCurrent(item.id - 1);
                      setDraft(item.body);
                      setShowList(false);
                    }}>
                    <Text numberOfLines={1} style={styles.label}>{item.title}</Text>
                  </Pressable>
                )} />
            </View>
          )}
          {(wide || !showList) && (
            <View style={styles.pane}>
              <View style={styles.toolbar}>
                {!wide && <Pressable accessibilityRole="button" onPress={() => setShowList(true)}>
                  <Text style={styles.action}>Notes</Text>
                </Pressable>}
                <Text numberOfLines={1} style={styles.title}>{notes[current].title}</Text>
                <Pressable accessibilityRole="button" accessibilityLabel="Save" onPress={save}>
                  <Text style={styles.action}>Save</Text>
                </Pressable>
              </View>
              <TextInput key={current} accessibilityLabel="Note" placeholder="Note" placeholderTextColor="#64748b"
                multiline textAlignVertical="top" value={draft} onChangeText={setDraft} style={styles.editor} />
            </View>
          )}
        </KeyboardAvoidingView>
      </SafeAreaView>
    </SafeAreaProvider>
  );
}

const styles = StyleSheet.create({
  screen: {flex: 1, backgroundColor: 'white'},
  panes: {flex: 1, flexDirection: 'row'},
  pane: {flex: 1},
  sidebar: {width: 260, borderRightColor: '#dbe2ea', borderRightWidth: 1},
  heading: {fontSize: 26, fontWeight: '700', color: '#142038', margin: 16},
  search: {marginHorizontal: 12, marginBottom: 8, backgroundColor: '#f1f5f9', color: '#142038',
    borderRadius: 8, fontSize: 16, paddingHorizontal: 12, height: 44},
  row: {height: 48, justifyContent: 'center', paddingHorizontal: 16},
  selected: {backgroundColor: '#e4edff'},
  label: {fontSize: 16, color: '#142038'},
  toolbar: {flexDirection: 'row', alignItems: 'center', borderBottomColor: '#dbe2ea', borderBottomWidth: 1},
  title: {flex: 1, fontSize: 17, fontWeight: '600', color: '#142038', marginLeft: 16},
  action: {color: '#154db5', fontWeight: '600', fontSize: 16, padding: 16},
  editor: {flex: 1, padding: 16, color: '#142038', fontSize: 17},
});
