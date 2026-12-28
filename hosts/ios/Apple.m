#import <TargetConditionals.h>
#if TARGET_OS_IOS
#import <UIKit/UIKit.h>
#import <objc/runtime.h>
#import "ios/BloodViewController.h"
@interface BloodSurface : UIView
@property(nonatomic,readonly) UITextField *input;
- (BOOL)send:(uint32_t)kind mods:(uint32_t)mods a:(int32_t)a b:(int32_t)b text:(NSData *)text;
@end
static __weak BloodSurface *surface;
static __weak BloodViewController *controller;
typedef UITextView Text;
typedef UIView Box;
#else
#import <AppKit/AppKit.h>
typedef NSTextView Text;
typedef NSScrollView Box;
static NSWindow *window(void) {
    for (NSWindow *w in NSApp.windows) {
        for (NSView *v in w.contentView.subviews)
            if ([v isKindOfClass:NSClassFromString(@"UiMetalView")]) return w;
    }
    return nil;
}
#endif

static NSString *string(const uint8_t *p, uint64_t n) {
    return [[NSString alloc] initWithBytes:p length:n encoding:NSUTF8StringEncoding] ?: @"";
}
static uint64_t offset(NSString *s, NSUInteger i) {
    return [[s substringToIndex:MIN(i, s.length)] lengthOfBytesUsingEncoding:NSUTF8StringEncoding];
}
static NSString *value(Text *t) {
#if TARGET_OS_IOS
    return t.text ?: @"";
#else
    return t.string ?: @"";
#endif
}
static bool marked(Text *t) {
#if TARGET_OS_IOS
    return t.markedTextRange != nil;
#else
    return t.hasMarkedText;
#endif
}
static void wake(void) {
#if TARGET_OS_IOS
    [surface send:1 mods:0 a:0 b:0 text:nil];
#else
    [NSApp postEvent:[NSEvent otherEventWithType:NSEventTypeApplicationDefined location:NSZeroPoint
        modifierFlags:0 timestamp:NSProcessInfo.processInfo.systemUptime windowNumber:0
        context:nil subtype:0 data1:0 data2:0] atStart:NO];
#endif
}

#if TARGET_OS_IOS
@interface Field : NSObject <UITextViewDelegate>
#else
@interface Field : NSObject <NSTextViewDelegate>
#endif
@property Text *text;
@property Box *box;
@property uint64_t revision;
@property BOOL dirty, syncing, visible;
@end
@implementation Field
- (void)changed {
    if (_syncing || marked(_text)) return;
    _dirty = YES;
    wake();
}
- (BOOL)replace:(NSRange)range with:(NSString *)insert {
    if (!insert || marked(_text)) return YES;
    NSString *s = value(_text);
    if (NSMaxRange(range) > s.length) return NO;
    NSString *lf = [[insert stringByReplacingOccurrencesOfString:@"\r\n" withString:@"\n"]
        stringByReplacingOccurrencesOfString:@"\r" withString:@"\n"];
    if ([[s stringByReplacingCharactersInRange:range withString:lf] lengthOfBytesUsingEncoding:NSUTF8StringEncoding] > 65536) return NO;
    if ([lf isEqualToString:insert]) return YES;
#if TARGET_OS_IOS
    _text.selectedRange = range;
    [_text insertText:lf];
#else
    [_text insertText:lf replacementRange:range];
#endif
    return NO;
}
#if TARGET_OS_IOS
- (BOOL)textView:(UITextView *)t shouldChangeTextInRange:(NSRange)r replacementText:(NSString *)s { return [self replace:r with:s]; }
- (void)textViewDidChange:(UITextView *)t { [self changed]; }
- (void)textViewDidChangeSelection:(UITextView *)t { [self changed]; }
- (void)textViewDidBeginEditing:(UITextView *)t { [self changed]; }
- (void)textViewDidEndEditing:(UITextView *)t { [self changed]; }
#else
- (BOOL)textView:(NSTextView *)t shouldChangeTextInRange:(NSRange)r replacementString:(NSString *)s { return [self replace:r with:s]; }
- (void)textDidChange:(NSNotification *)n { [self changed]; }
- (void)textViewDidChangeSelection:(NSNotification *)n { [self changed]; }
- (void)textDidBeginEditing:(NSNotification *)n { [self changed]; }
- (void)textDidEndEditing:(NSNotification *)n { [self changed]; }
#endif
@end

static NSMutableDictionary<NSNumber *, Field *> *fields;
static uint64_t current;
static bool isDark;
static CGRect bounds;
static NSString *label;
static NSString *draft;
static bool sceneFocused;
bool apple_has_editor(uint64_t uid) {
    return fields[@(uid)] != nil;
}
#ifdef APP_DEV
static NSMutableArray *nodes;
static NSDictionary *frame;
static NSString *capturePath;
static void reply(NSString *path, NSDictionary *object);
static void startAgent(void);
#endif

void apple_setup(void) {
    @autoreleasepool {
        NSFileManager *fm = NSFileManager.defaultManager;
        NSString *base = [fm URLsForDirectory:NSApplicationSupportDirectory inDomains:NSUserDomainMask].firstObject.path;
        base = [base stringByAppendingPathComponent:NSBundle.mainBundle.bundleIdentifier];
#ifdef APP_DEV
        NSString *test = NSProcessInfo.processInfo.environment[@"APP_FILES_DIR"];
        if (test.length) base = test;
#endif
        [fm createDirectoryAtPath:base withIntermediateDirectories:YES attributes:@{NSFilePosixPermissions:@0700} error:nil];
        setenv("APP_FILES_DIR", base.fileSystemRepresentation, 1);
        draft = [base stringByAppendingPathComponent:@"draft.json"];
#ifdef APP_DEV
        startAgent();
#endif
    }
}
bool apple_dark(void) {
#if TARGET_OS_IOS
    return surface.traitCollection.userInterfaceStyle == UIUserInterfaceStyleDark;
#else
    return [[NSApp.effectiveAppearance bestMatchFromAppearancesWithNames:@[NSAppearanceNameAqua, NSAppearanceNameDarkAqua]]
        isEqualToString:NSAppearanceNameDarkAqua];
#endif
}
bool apple_reduced(void) {
#if TARGET_OS_IOS
    return UIAccessibilityIsReduceMotionEnabled();
#else
    return NSWorkspace.sharedWorkspace.accessibilityDisplayShouldReduceMotion;
#endif
}
float apple_scale(void) {
#if TARGET_OS_IOS
    return [UIFont preferredFontForTextStyle:UIFontTextStyleBody].pointSize / 17;
#else
    return [NSFont preferredFontForTextStyle:NSFontTextStyleBody options:@{}].pointSize / 13;
#endif
}
float apple_safe_top(void) {
#if TARGET_OS_IOS
    return 0.0f;
#else
    NSWindow *w = window();
    // No window yet: report the standard title bar height. Once a window exists,
    // trust the real inset, including a true 0 (for example in full screen).
    if (!w) return 28.0f;
    NSRect content = w.contentView.bounds;
    NSRect layout = w.contentLayoutRect;
    float inset = (float)(NSMaxY(content) - NSMaxY(layout));
    return inset > 0.0f ? inset : 0.0f;
#endif
}
uint64_t apple_draft(uint8_t *out, uint64_t cap) {
    NSData *data = [NSData dataWithContentsOfFile:draft];
    if (data.length > cap) return 0;
    [data getBytes:out length:data.length];
    return data.length;
}
bool apple_capturing(void) {
#ifdef APP_DEV
    return capturePath != nil;
#else
    return false;
#endif
}
void apple_save(const uint8_t *bytes, uint64_t n) {
#ifdef APP_DEV
    if (capturePath) {
        NSMutableArray *values = [NSMutableArray arrayWithCapacity:n];
        for (uint64_t i=0; i<n; i++) [values addObject:@(bytes[i])];
        reply(capturePath, @{@"snapshot":values});
        capturePath = nil;
        return;
    }
#endif
    if (n && n <= 65536) [[NSData dataWithBytes:bytes length:n] writeToFile:draft atomically:YES];
    else [NSFileManager.defaultManager removeItemAtPath:draft error:nil];
}
void apple_begin(uint64_t session, bool dark) {
    bool style_changed = isDark != dark;
    isDark = dark;
#if TARGET_OS_IOS
    // The status bar follows the app's root background; the window keeps the system appearance.
    if (style_changed && controller) [controller setNeedsStatusBarAppearanceUpdate];
#endif
    if (session != current || !fields) {
        for (Field *f in fields.allValues) [f.box removeFromSuperview];
        current = session;
        fields = [NSMutableDictionary dictionary];
    }
    for (Field *f in fields.allValues) f.visible = NO;
#ifdef APP_DEV
    nodes = [NSMutableArray array];
#endif
}
bool apple_focused(uint64_t uid) {
    Text *t = fields[@(uid)].text;
#if TARGET_OS_IOS
    return t.isFirstResponder;
#else
    return t && t.window.firstResponder == t;
#endif
}
void apple_node(uint64_t uid, const uint8_t *key, uint64_t k, const uint8_t *p, uint64_t n,
                const uint8_t *vp, uint64_t vn, uint8_t role, float x, float y, float w, float h,
                float fx, float fy, float fw, float fh, bool focused) {
    bounds = CGRectMake(x,y,w,h);
    label = string(p,n);
    sceneFocused = focused;
#ifdef APP_DEV
    NSString *fieldValue = string(vp,vn);
    [nodes addObject:[@{@"id":string(key,k), @"uid":@(uid), @"name":label, @"value":fieldValue, @"role":@(role),
        @"x":@(CGRectGetMidX(bounds)), @"y":@(CGRectGetMidY(bounds)),
        @"w":@(bounds.size.width), @"h":@(bounds.size.height),
        @"fx":@(fx + fw / 2.0f), @"fy":@(fy + fh / 2.0f), @"fw":@(fw), @"fh":@(fh),
        @"focused":@(focused)} mutableCopy]];
#endif
}
void apple_field(uint64_t uid, uint64_t revision, const uint8_t *p, uint64_t n, uint64_t a, uint64_t b, bool focus) {
    Field *f = fields[@(uid)];
    BOOL fresh = !f;
    if (fresh) {
        fields[@(uid)] = f = [Field new];
        f.syncing = YES;
#if TARGET_OS_IOS
        f.text = [[UITextView alloc] initWithFrame:bounds];
        f.box = f.text;
        f.text.adjustsFontForContentSizeCategory = YES;
        f.text.font = [UIFont preferredFontForTextStyle:UIFontTextStyleBody];
        f.text.autocorrectionType = UITextAutocorrectionTypeNo;
        f.text.autocapitalizationType = UITextAutocapitalizationTypeNone;
        f.text.contentInsetAdjustmentBehavior = UIScrollViewContentInsetAdjustmentNever;
        [surface addSubview:f.box];
#else
        f.box = [NSTextView scrollableTextView];
        f.text = (NSTextView *)f.box.documentView;
        f.text.richText = NO;
        f.text.allowsUndo = YES;
        f.text.automaticQuoteSubstitutionEnabled = NO;
        f.text.automaticDashSubstitutionEnabled = NO;
        f.text.textContainerInset = NSMakeSize(6,8);
        [window().contentView addSubview:f.box];
#endif
        f.text.delegate = f;
    }
    f.visible = YES;
    f.syncing = YES;
    f.text.accessibilityLabel = label;
#if TARGET_OS_IOS
    f.box.frame = bounds;
    f.text.overrideUserInterfaceStyle = isDark ? UIUserInterfaceStyleDark : UIUserInterfaceStyleLight;
    f.text.backgroundColor = isDark ? [UIColor colorWithRed:25/255.0 green:29/255.0 blue:35/255.0 alpha:1]
        : [UIColor colorWithRed:1 green:254/255.0 blue:250/255.0 alpha:1];
    f.text.textColor = UIColor.labelColor;
    NSMutableArray *ax = [surface.accessibilityElements mutableCopy];
    for (NSUInteger i = 0; i < ax.count; i++) {
        if ([ax[i] respondsToSelector:@selector(node)] && [[ax[i] valueForKey:@"node"] isEqual:@(uid)]) ax[i] = f.text;
    }
    surface.accessibilityElements = ax;
#else
    NSView *root = f.box.superview;
    CGRect rect = bounds;
    if (!root.isFlipped) rect.origin.y = NSHeight(root.bounds) - NSMaxY(rect);
    f.box.frame = rect;
    f.box.appearance = [NSAppearance appearanceNamed:isDark ? NSAppearanceNameDarkAqua : NSAppearanceNameAqua];
    f.text.backgroundColor = isDark ? [NSColor colorWithSRGBRed:25/255.0 green:29/255.0 blue:35/255.0 alpha:1]
        : [NSColor colorWithSRGBRed:1 green:254/255.0 blue:250/255.0 alpha:1];
    f.text.textColor = NSColor.textColor;
    if (f.text.font.pointSize != 15 * apple_scale()) f.text.font = [NSFont systemFontOfSize:15 * apple_scale()];
#endif
    if (fresh || revision != f.revision) {
        f.revision = revision;
        f.dirty = NO;
        NSString *s = string(p,n);
        NSUInteger lo = string(p,MIN(n,MIN(a,b))).length, hi = string(p,MIN(n,MAX(a,b))).length;
#if TARGET_OS_IOS
        [f.text unmarkText];
        f.text.text = s;
#else
        [f.text unmarkText];
        f.text.string = s;
#endif
        [f.text.undoManager removeAllActionsWithTarget:f.text];
        f.text.selectedRange = NSMakeRange(lo,hi >= lo ? hi-lo : 0);
        if (focus || sceneFocused) {
#if TARGET_OS_IOS
            [f.text becomeFirstResponder];
#else
            [f.text.window makeFirstResponder:f.text];
#endif
        }
    }
    if (sceneFocused && !apple_focused(uid) && !f.dirty) {
#if TARGET_OS_IOS
        [f.text becomeFirstResponder];
#else
        [f.text.window makeFirstResponder:f.text];
#endif
    }
    f.syncing = NO;
#ifdef APP_DEV
    nodes.lastObject[@"focused"] = @(apple_focused(uid));
#endif
}
void apple_finish(const uint8_t *p, uint64_t n, const uint8_t *s, uint64_t m, uint64_t pending) {
    for (NSNumber *uid in fields.allKeys) {
        Field *f = fields[uid];
        if (!f.visible) {
            f.text.delegate = nil;
            [f.box removeFromSuperview];
            [fields removeObjectForKey:uid];
#if TARGET_OS_IOS
            dispatch_async(dispatch_get_main_queue(), ^{
                CGSize size = surface.bounds.size;
                [surface send:2 mods:0 a:floor(size.width)*16 b:floor(size.height)*16 text:nil];
            });
#endif
        }
    }
#ifdef APP_DEV
    frame = @{@"nodes":nodes, @"text":string(p,n), @"status":string(s,m), @"pending":@(pending)};
#endif
}
bool apple_dirty(uint64_t session, uint64_t uid, uint64_t revision) {
    Field *f = fields[@(uid)];
    return current == session && f.dirty && revision == f.revision && !marked(f.text);
}
uint64_t apple_read(uint64_t uid, uint8_t *out, uint64_t cap, uint64_t *pos, uint64_t count) {
    Field *f = fields[@(uid)];
    NSString *s = value(f.text);
    NSData *data = [s dataUsingEncoding:NSUTF8StringEncoding];
    if (data.length > cap || count < 2) return cap+1;
    f.dirty = NO;
    NSRange r = f.text.selectedRange;
    pos[0] = offset(s,r.location);
    pos[1] = offset(s,NSMaxRange(r));
    [data getBytes:out length:data.length];
    return data.length;
}

#if TARGET_OS_IOS
// Light status bar text over a dark app in light mode, without pinning the window's interface
// style (which would stop the app following system appearance changes).
static Class status_bar_controller(void) {
    static Class cls = Nil;
    if (cls) return cls;
    cls = objc_allocateClassPair(BloodViewController.class, "BloodStatusBarController", 0);
    if (!cls) return BloodViewController.class;
    IMP style = imp_implementationWithBlock(^UIStatusBarStyle(id self) {
        (void)self;
        return isDark ? UIStatusBarStyleLightContent : UIStatusBarStyleDarkContent;
    });
    Method base = class_getInstanceMethod(UIViewController.class, @selector(preferredStatusBarStyle));
    class_addMethod(cls, @selector(preferredStatusBarStyle), style, method_getTypeEncoding(base));
    objc_registerClassPair(cls);
    return cls;
}
@interface Scene : UIResponder <UIWindowSceneDelegate>
@property(nonatomic,strong) UIWindow *window;
@end
@implementation Scene
- (void)scene:(UIScene *)scene willConnectToSession:(UISceneSession *)session options:(UISceneConnectionOptions *)options {
    apple_setup();
    self.window = [[UIWindow alloc] initWithWindowScene:(UIWindowScene *)scene];
    BloodViewController *vc = [[status_bar_controller() alloc] initWithSnapshotURL:[NSURL fileURLWithPath:draft]];
    controller = vc;
    self.window.rootViewController = vc;
    for (UIView *v in vc.view.subviews) if ([v isKindOfClass:BloodSurface.class]) surface = (BloodSurface *)v;
    [self.window makeKeyAndVisible];
    [surface registerForTraitChanges:@[UITraitUserInterfaceStyle.class, UITraitPreferredContentSizeCategory.class]
        withHandler:^(id<UITraitEnvironment> object, UITraitCollection *previous) { wake(); }];
    [NSNotificationCenter.defaultCenter addObserver:self selector:@selector(refresh:)
        name:UIAccessibilityReduceMotionStatusDidChangeNotification object:nil];
}
- (void)refresh:(NSNotification *)note { wake(); }
- (void)sceneWillResignActive:(UIScene *)scene { [surface send:257 mods:0 a:0 b:0 text:nil]; }
- (void)sceneDidBecomeActive:(UIScene *)scene {
    if (current) apple_save(NULL,0);
    [surface send:259 mods:0 a:0 b:0 text:nil];
}
@end
@interface App : UIResponder <UIApplicationDelegate>
@end
@implementation App
- (UISceneConfiguration *)application:(UIApplication *)app configurationForConnectingSceneSession:(UISceneSession *)session options:(UISceneConnectionOptions *)options {
    UISceneConfiguration *config = [[UISceneConfiguration alloc] initWithName:nil sessionRole:session.role];
    config.delegateClass = Scene.class;
    return config;
}
@end
int main(int argc, char **argv) {
    @autoreleasepool { return UIApplicationMain(argc, argv, nil, NSStringFromClass(App.class)); }
}
#endif

#ifdef APP_DEV
#include "Agent.h"
#endif
