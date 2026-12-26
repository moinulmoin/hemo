#import <Foundation/Foundation.h>
#import <TargetConditionals.h>
#if TARGET_OS_IPHONE
#import <UIKit/UIKit.h>
#else
#import <AppKit/AppKit.h>
#endif

@interface DeviceTransfer : NSObject <NSURLSessionDataDelegate>
@property(nonatomic, strong) NSMutableData *body;
@property(nonatomic, strong) dispatch_semaphore_t finished;
@property(nonatomic) int status;
@end

@implementation DeviceTransfer
- (void)URLSession:(NSURLSession *)session task:(NSURLSessionTask *)task
        willPerformHTTPRedirection:(NSHTTPURLResponse *)response
        newRequest:(NSURLRequest *)request
        completionHandler:(void (^)(NSURLRequest *))completion {
    completion(nil);
}
- (void)URLSession:(NSURLSession *)session dataTask:(NSURLSessionDataTask *)task
        didReceiveData:(NSData *)chunk {
    if (chunk.length > 65536 - self.body.length) {
        self.status = -4;
        [task cancel];
    } else [self.body appendData:chunk];
}
- (void)URLSession:(NSURLSession *)session task:(NSURLSessionTask *)task
        didCompleteWithError:(NSError *)error {
    NSInteger status = [(NSHTTPURLResponse *)task.response statusCode];
    if (self.status != -4)
        self.status = error || status < 100 || status > 599 ? -5 : (int)status;
    dispatch_semaphore_signal(self.finished);
}
@end

static int apple_http(int op, NSURL *url, uint8_t *data, size_t *length) {
    DeviceTransfer *transfer = [DeviceTransfer new];
    transfer.body = [NSMutableData data];
    transfer.finished = dispatch_semaphore_create(0);
    NSURLSessionConfiguration *config = [NSURLSessionConfiguration ephemeralSessionConfiguration];
    config.timeoutIntervalForResource = 30;
    config.HTTPCookieStorage = nil;
    config.URLCredentialStorage = nil;
    NSURLSession *session = [NSURLSession sessionWithConfiguration:config delegate:transfer delegateQueue:nil];
    NSMutableURLRequest *request = [NSMutableURLRequest requestWithURL:url];
    if (op == 10) {
        request.HTTPMethod = @"POST";
        request.HTTPBody = [NSData dataWithBytes:data length:*length];
        [request setValue:@"text/plain; charset=utf-8" forHTTPHeaderField:@"Content-Type"];
    }
    [[session dataTaskWithRequest:request] resume];
    dispatch_semaphore_wait(transfer.finished, DISPATCH_TIME_FOREVER);
    [session finishTasksAndInvalidate];
    if (transfer.status < 0) return transfer.status;
    *length = transfer.body.length;
    if (*length) memcpy(data, transfer.body.bytes, *length);
    return transfer.status * 100000 + 2 + (int)*length;
}

int apple_device(int op, const char *key, uint8_t *data, size_t *length) {
    @autoreleasepool {
        NSURL *url = nil;
        if (op == 9 || op == 10 || op == 13) {
            url = [NSURL URLWithString:[NSString stringWithUTF8String:key]];
            if (!url.host.length || ![url.scheme isEqualToString:@"https"]) return -7;
            if (op != 13) return apple_http(op, url, data, length);
        }
        __block int result = -2;
        if (op == 13) {
#if TARGET_OS_IPHONE
            dispatch_semaphore_t done = dispatch_semaphore_create(0);
            dispatch_async(dispatch_get_main_queue(), ^{
                [[UIApplication sharedApplication] openURL:url options:@{} completionHandler:^(BOOL ok) {
                    result = ok ? 1 : -1;
                    dispatch_semaphore_signal(done);
                }];
            });
            dispatch_semaphore_wait(done, DISPATCH_TIME_FOREVER);
#else
            dispatch_sync(dispatch_get_main_queue(), ^{
                result = [[NSWorkspace sharedWorkspace] openURL:url] ? 1 : -1;
            });
#endif
            return result;
        }
        if (op != 11 && op != 12) return -2;
        dispatch_sync(dispatch_get_main_queue(), ^{
            if (op == 12) {
                NSString *text = [[NSString alloc] initWithBytes:data length:*length encoding:NSUTF8StringEncoding];
                if (!text) { result = -1; return; }
#if TARGET_OS_IPHONE
                [UIPasteboard generalPasteboard].string = text;
                result = 1;
#else
                NSPasteboard *board = [NSPasteboard generalPasteboard];
                [board clearContents];
                result = [board setString:text forType:NSPasteboardTypeString] ? 1 : -1;
#endif
            } else {
#if TARGET_OS_IPHONE
                NSString *text = [UIPasteboard generalPasteboard].string;
#else
                NSString *text = [[NSPasteboard generalPasteboard] stringForType:NSPasteboardTypeString];
#endif
                if (!text) { result = -3; return; }
                NSData *bytes = [text dataUsingEncoding:NSUTF8StringEncoding];
                if (bytes.length > 65536) { result = -4; return; }
                if (bytes.length) memcpy(data, bytes.bytes, bytes.length);
                *length = bytes.length;
                result = 2 + (int)*length;
            }
        });
        return result;
    }
}
