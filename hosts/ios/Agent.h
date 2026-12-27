#if !TARGET_OS_IOS
#import <ScreenCaptureKit/ScreenCaptureKit.h>
static id findAX(id item, NSNumber *uid) {
    if ([item respondsToSelector:@selector(nodeId)] && [[item valueForKey:@"nodeId"] isEqual:uid]) return item;
    if ([item respondsToSelector:@selector(accessibilityChildren)])
        for (id child in [item accessibilityChildren]) {
            id hit = findAX(child,uid);
            if (hit) return hit;
        }
    return nil;
}
static void click(NSWindow *w, NSPoint point, NSEventType type) {
    NSEvent *event = [NSEvent mouseEventWithType:type location:point modifierFlags:0
        timestamp:NSProcessInfo.processInfo.systemUptime windowNumber:w.windowNumber
        context:nil eventNumber:0 clickCount:1 pressure:1];
    [NSApp postEvent:event atStart:NO];
}
#endif

static NSDictionary *failure(NSString *message) {
    return @{@"error":@"Unsupported", @"message":message};
}
static NSDictionary *command(NSDictionary *q) {
    NSString *op = q[@"op"];
    NSNumber *uid = q[@"uid"];
    Text *t = fields[uid].text;
    NSDictionary *ok = @{@"ok":@YES};
    if ([op isEqual:@"see"]) {
        for (NSMutableDictionary *node in nodes)
            if (fields[node[@"uid"]]) node[@"focused"] = @(apple_focused([node[@"uid"] unsignedLongLongValue]));
        return frame;
    }
    if ([op isEqual:@"tap"]) {
        CGFloat x = [q[@"x"] doubleValue], y = [q[@"y"] doubleValue];
#if TARGET_OS_IOS
        if (t) {
            if (![t becomeFirstResponder]) return failure(@"Editor refused focus");
            UITextPosition *pos = [t closestPositionToPoint:[t convertPoint:CGPointMake(x,y) fromView:surface]];
            if (pos) t.selectedTextRange = [t textRangeFromPosition:pos toPosition:pos];
        } else {
            if (![surface send:4 mods:0 a:lrint(x*16) b:lrint(y*16) text:nil] ||
                ![surface send:5 mods:0 a:lrint(x*16) b:lrint(y*16) text:nil]) return failure(@"Surface not ready");
        }
#else
        NSWindow *w = window();
        NSPoint point = [w.contentView convertPoint:NSMakePoint(x,NSHeight(w.contentView.bounds)-y) toView:nil];
        click(w,point,NSEventTypeLeftMouseDown);
        click(w,point,NSEventTypeLeftMouseUp);
#endif
        return ok;
    }
    if ([op isEqual:@"activate"]) {
#if TARGET_OS_IOS
        for (id item in surface.accessibilityElements)
            if ([item respondsToSelector:@selector(node)] && [[item valueForKey:@"node"] isEqual:uid] &&
                [item accessibilityActivate]) return ok;
#else
        if ([findAX(window().contentView,uid) accessibilityPerformPress]) return ok;
#endif
        return failure(@"No accessibility action");
    }
    if ([op isEqual:@"back"]) {
#if TARGET_OS_IOS
        [surface send:258 mods:0 a:0 b:0 text:nil];
#else
        NSWindow *w = window();
        for (NSView *v in w.contentView.subviews)
            if ([v isKindOfClass:NSClassFromString(@"UiMetalView")]) [w makeFirstResponder:v];
        [NSApp postEvent:[NSEvent keyEventWithType:NSEventTypeKeyDown location:NSZeroPoint modifierFlags:0
            timestamp:NSProcessInfo.processInfo.systemUptime windowNumber:w.windowNumber context:nil
            characters:@"\e" charactersIgnoringModifiers:@"\e" isARepeat:NO keyCode:53] atStart:NO];
#endif
        return ok;
    }
    if (!t) {
        for (NSDictionary *node in nodes) {
            if (![node[@"uid"] isEqual:uid] || ![node[@"focused"] boolValue] || ![node[@"role"] isEqual:@8]) continue;
#if TARGET_OS_IOS
            if (!surface.input.isFirstResponder) break;
            if ([op isEqual:@"type"]) [surface.input insertText:q[@"text"]];
            else if ([op isEqual:@"enter"]) [surface.input insertText:@"\n"];
            else if ([op isEqual:@"select"]) {
                NSInteger count = [q[@"text"] integerValue];
                NSString *s = surface.input.text ?: @"";
                if (count < 0) count = 0;
                if (count > (NSInteger)s.length) count = (NSInteger)s.length;
                UITextPosition *start = [surface.input beginningOfDocument];
                UITextPosition *end = [surface.input positionFromPosition:start offset:count];
                if (!start || !end) break;
                surface.input.selectedTextRange = [surface.input textRangeFromPosition:start toPosition:end];
                if ([surface.input.delegate respondsToSelector:@selector(textFieldDidChangeSelection:)])
                    [surface.input.delegate textFieldDidChangeSelection:surface.input];
            }
            else return failure(@"Unsupported single-line action");
#else
            id responder = window().firstResponder;
            if (![responder isKindOfClass:NSClassFromString(@"UiMetalView")]) break;
            if ([op isEqual:@"select"]) {
                NSWindow *w = window();
                NSInteger count = [q[@"text"] integerValue];
                for (NSView *v in w.contentView.subviews)
                    if ([v isKindOfClass:NSClassFromString(@"UiMetalView")]) [w makeFirstResponder:v];
                [NSApp postEvent:[NSEvent keyEventWithType:NSEventTypeKeyDown location:NSZeroPoint modifierFlags:0
                    timestamp:NSProcessInfo.processInfo.systemUptime windowNumber:w.windowNumber context:nil
                    characters:@"\uf729" charactersIgnoringModifiers:@"\uf729" isARepeat:NO keyCode:115] atStart:NO];
                for (NSInteger i = 0; i < count; i++) {
                    NSEvent *down = [NSEvent keyEventWithType:NSEventTypeKeyDown location:NSZeroPoint
                        modifierFlags:NSEventModifierFlagShift timestamp:NSProcessInfo.processInfo.systemUptime
                        windowNumber:w.windowNumber context:nil characters:@"\uf703"
                        charactersIgnoringModifiers:@"\uf703" isARepeat:NO keyCode:124];
                    NSEvent *up = [NSEvent keyEventWithType:NSEventTypeKeyUp location:NSZeroPoint
                        modifierFlags:NSEventModifierFlagShift timestamp:NSProcessInfo.processInfo.systemUptime
                        windowNumber:w.windowNumber context:nil characters:@"\uf703"
                        charactersIgnoringModifiers:@"\uf703" isARepeat:NO keyCode:124];
                    [NSApp postEvent:down atStart:NO];
                    [NSApp postEvent:up atStart:NO];
                }
                wake();
                return ok;
            }
            if (![op isEqual:@"type"]) return failure(@"Unsupported single-line action");
            [responder insertText:q[@"text"] replacementRange:NSMakeRange(NSNotFound,0)];
            wake();
#endif
            return ok;
        }
        return failure(@"No editable field");
    }
    if (!apple_focused(uid.unsignedLongLongValue)) return failure(@"Editor does not have focus");
    if ([op isEqual:@"left"]) {
        NSRange r = t.selectedRange;
        if (!r.length && r.location) r = [value(t) rangeOfComposedCharacterSequenceAtIndex:r.location-1];
        t.selectedRange = NSMakeRange(r.location,0);
    } else if ([op isEqual:@"end"]) {
        t.selectedRange = NSMakeRange(value(t).length,0);
    } else if ([op isEqual:@"enter"] || [op isEqual:@"type"]) {
        NSString *insert = [op isEqual:@"enter"] ? @"\n" : q[@"text"];
#if TARGET_OS_IOS
        [t insertText:insert];
#else
        [t insertText:insert replacementRange:t.selectedRange];
#endif
    } else return failure(@"Unknown operation");
    [fields[uid] changed];
    return ok;
}
static void reply(NSString *path, NSDictionary *object) {
    [[NSJSONSerialization dataWithJSONObject:object options:0 error:nil] writeToFile:path atomically:YES];
}
#if !TARGET_OS_IOS
static void screenshot(NSString *path) {
    NSInteger number = window().windowNumber;
    [SCShareableContent getShareableContentExcludingDesktopWindows:YES onScreenWindowsOnly:YES
        completionHandler:^(SCShareableContent *content, NSError *error) {
        for (SCWindow *w in content.windows) {
            if (w.windowID != number) continue;
            SCContentFilter *filter = [[SCContentFilter alloc] initWithDesktopIndependentWindow:w];
            SCStreamConfiguration *config = [SCStreamConfiguration new];
            CGFloat scale = window().backingScaleFactor ?: 1.0;
            config.width = lrint(w.frame.size.width * scale);
            config.height = lrint(w.frame.size.height * scale);
            config.showsCursor = NO;
            [SCScreenshotManager captureImageWithFilter:filter configuration:config
                completionHandler:^(CGImageRef image, NSError *error) {
                if (!image) { reply(path,failure(@"Screen capture unavailable")); return; }
                NSData *png = [[[NSBitmapImageRep alloc] initWithCGImage:image] representationUsingType:NSBitmapImageFileTypePNG properties:@{}];
                reply(path,@{@"png":[png base64EncodedStringWithOptions:0]});
            }];
            return;
        }
        reply(path,failure(@"Window unavailable"));
    }];
}
#endif
#ifdef APP_RELOAD
static NSString *reloadPath, *reloadResponse;
static __weak NSTextView *reloadFocus;
uint64_t reload_read(uint8_t *buf, uint64_t cap) {
    if (!reloadPath) return 0;
    NSData *data = [reloadPath dataUsingEncoding:NSUTF8StringEncoding];
    reloadPath = nil;
    if (!data.length || data.length > cap) {
        reply(reloadResponse, @{@"result":@(-1)});
        return 0;
    }
    memcpy(buf, data.bytes, data.length);
    for (Field *field in fields.allValues) {
        if (field.text.window.firstResponder == field.text) reloadFocus = field.text;
    }
    return data.length;
}
void reload_reply(int32_t result) {
    if (reloadFocus) [reloadFocus.window makeFirstResponder:reloadFocus];
    reloadFocus = nil;
    reply(reloadResponse, @{@"result":@(result)});
    reloadResponse = nil;
}
#endif
static void startAgent(void) {
    static NSTimer *timer;
    NSString *token = NSProcessInfo.processInfo.environment[@"APP_AGENT_TOKEN"];
    if (timer || token.length != 64) return;
    NSString *base = draft.stringByDeletingLastPathComponent;
    NSString *request = [base stringByAppendingPathComponent:@"request"];
    NSString *response = [base stringByAppendingPathComponent:@"response"];
#if !TARGET_OS_IOS
    __block NSDictionary *inspection;
#endif
    timer = [NSTimer timerWithTimeInterval:0.016 repeats:YES block:^(NSTimer *unused) {
        if (!frame || !nodes.count) return;
#if !TARGET_OS_IOS
        if (inspection) {
            reply(response,command(inspection));
            inspection = nil;
            return;
        }
#endif
        NSData *bytes = [NSData dataWithContentsOfFile:request];
        if (!bytes) return;
        [NSFileManager.defaultManager removeItemAtPath:request error:nil];
        NSDictionary *q = [NSJSONSerialization JSONObjectWithData:bytes options:0 error:nil];
        if (![q[@"token"] isEqual:token]) return;
#ifdef APP_RELOAD
        if ([q[@"op"] isEqual:@"reload"]) {
            reloadPath = q[@"text"];
            reloadResponse = response;
            wake();
            return;
        }
#endif
        if ([q[@"op"] isEqual:@"snapshot"]) {
            capturePath = response;
            wake();
            return;
        }
#if !TARGET_OS_IOS
        if ([q[@"op"] isEqual:@"shot"]) { screenshot(response); return; }
        if ([q[@"op"] isEqual:@"see"]) {
            inspection = q;
            wake();
            return;
        }
#endif
        reply(response,command(q));
    }];
    [[NSRunLoop mainRunLoop] addTimer:timer forMode:NSRunLoopCommonModes];
}
