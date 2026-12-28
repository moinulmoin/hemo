#define VK_USE_PLATFORM_ANDROID_KHR
#include <vulkan/vulkan.h>
#include <android/native_window_jni.h>
#include <android/log.h>
#include <time.h>
#include <stdlib.h>

static void mark(const char *s) {
    struct timespec ts;
    clock_gettime(CLOCK_BOOTTIME,&ts);
    __android_log_print(ANDROID_LOG_INFO,"OTrace","%s %lld",s,(long long)ts.tv_sec*1000000000+ts.tv_nsec);
}
#define OK(expr) do { VkResult vkr=(expr); if (vkr != VK_SUCCESS) __android_log_assert(NULL,"OTrace","line %d status %d",__LINE__,(int)vkr); } while (0)

JNIEXPORT void JNICALL Java_app_notes_Main_show(JNIEnv *env,jclass cls,jobject surface) {
    ANativeWindow *win=ANativeWindow_fromSurface(env,surface);
    mark("vk");
    VkApplicationInfo app={.sType=VK_STRUCTURE_TYPE_APPLICATION_INFO,.apiVersion=VK_API_VERSION_1_1};
    const char *ex[]={"VK_KHR_surface","VK_KHR_android_surface"};
    VkInstanceCreateInfo ci={.sType=VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO,.pApplicationInfo=&app,.enabledExtensionCount=2,.ppEnabledExtensionNames=ex};
    VkInstance i;
    OK(vkCreateInstance(&ci,0,&i));
    VkSurfaceKHR s;
    VkAndroidSurfaceCreateInfoKHR si={.sType=VK_STRUCTURE_TYPE_ANDROID_SURFACE_CREATE_INFO_KHR,.window=win};
    OK(vkCreateAndroidSurfaceKHR(i,&si,0,&s));
    VkPhysicalDevice pd[16];
    uint32_t n=16;
    OK(vkEnumeratePhysicalDevices(i,&n,pd));
    if (!n) abort();
    VkQueueFamilyProperties qf[16];
    n=16;
    vkGetPhysicalDeviceQueueFamilyProperties(pd[0],&n,qf);
    uint32_t qidx=0;
    for (;qidx<n;qidx++){
        VkBool32 can=0;
        OK(vkGetPhysicalDeviceSurfaceSupportKHR(pd[0],qidx,s,&can));
        if (can && (qf[qidx].queueFlags&VK_QUEUE_GRAPHICS_BIT)) break;
    }
    if(qidx==n) abort();
    mark("picked");
    float priority=1;
    VkDeviceQueueCreateInfo qi={.sType=VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO,.queueFamilyIndex=qidx,.queueCount=1,.pQueuePriorities=&priority};
    const char *swap="VK_KHR_swapchain";
    VkDeviceCreateInfo dc={.sType=VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,.queueCreateInfoCount=1,.pQueueCreateInfos=&qi,.enabledExtensionCount=1,.ppEnabledExtensionNames=&swap};
    VkDevice d;
    OK(vkCreateDevice(pd[0],&dc,0,&d));
    VkQueue q;
    vkGetDeviceQueue(d,qidx,0,&q);
    mark("device");
    VkSurfaceCapabilitiesKHR caps;
    OK(vkGetPhysicalDeviceSurfaceCapabilitiesKHR(pd[0],s,&caps));
    VkSurfaceFormatKHR formats[128];
    n=128;
    OK(vkGetPhysicalDeviceSurfaceFormatsKHR(pd[0],s,&n,formats));
    if (!n || !(caps.supportedUsageFlags&VK_IMAGE_USAGE_TRANSFER_DST_BIT)) abort();
    VkExtent2D extent=caps.currentExtent;
    if(extent.width==UINT32_MAX) extent=(VkExtent2D){ANativeWindow_getWidth(win),ANativeWindow_getHeight(win)};
    VkSwapchainCreateInfoKHR sci={.sType=VK_STRUCTURE_TYPE_SWAPCHAIN_CREATE_INFO_KHR,.surface=s,.minImageCount=caps.minImageCount,
        .imageFormat=formats[0].format,.imageColorSpace=formats[0].colorSpace,.imageExtent=extent,.imageArrayLayers=1,
        .imageUsage=VK_IMAGE_USAGE_TRANSFER_DST_BIT,.preTransform=caps.currentTransform,
        .compositeAlpha=(caps.supportedCompositeAlpha&VK_COMPOSITE_ALPHA_OPAQUE_BIT_KHR)?VK_COMPOSITE_ALPHA_OPAQUE_BIT_KHR:VK_COMPOSITE_ALPHA_INHERIT_BIT_KHR,
        .presentMode=VK_PRESENT_MODE_FIFO_KHR,.clipped=VK_TRUE};
    VkSwapchainKHR sc;
    OK(vkCreateSwapchainKHR(d,&sci,0,&sc));
    VkImage images[32];
    n=32;
    OK(vkGetSwapchainImagesKHR(d,sc,&n,images));
    VkCommandPoolCreateInfo pc={.sType=VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO,.queueFamilyIndex=qidx};
    VkCommandPool pool;
    OK(vkCreateCommandPool(d,&pc,0,&pool));
    VkCommandBufferAllocateInfo ai={.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO,.commandPool=pool,.commandBufferCount=1};
    VkCommandBuffer cmd;
    OK(vkAllocateCommandBuffers(d,&ai,&cmd));
    VkSemaphoreCreateInfo sm={.sType=VK_STRUCTURE_TYPE_SEMAPHORE_CREATE_INFO};
    VkSemaphore start,end;
    OK(vkCreateSemaphore(d,&sm,0,&start));
    OK(vkCreateSemaphore(d,&sm,0,&end));
    mark("ready");
    uint32_t idx;
    OK(vkAcquireNextImageKHR(d,sc,UINT64_MAX,start,VK_NULL_HANDLE,&idx));
    mark("acquired");
    VkCommandBufferBeginInfo bi={.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO,.flags=VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT};
    OK(vkBeginCommandBuffer(cmd,&bi));
    VkImageMemoryBarrier b={.sType=VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER,.dstAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT,.newLayout=VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,
        .srcQueueFamilyIndex=VK_QUEUE_FAMILY_IGNORED,.dstQueueFamilyIndex=VK_QUEUE_FAMILY_IGNORED,.image=images[idx],.subresourceRange={VK_IMAGE_ASPECT_COLOR_BIT,0,1,0,1}};
    vkCmdPipelineBarrier(cmd,VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT,0,0,0,0,0,1,&b);
    VkClearColorValue color={.float32={0.15f,0.35f,0.8f,1}};
    vkCmdClearColorImage(cmd,images[idx],b.newLayout,&color,1,&b.subresourceRange);
    b.srcAccessMask=b.dstAccessMask;
    b.dstAccessMask=0;
    b.oldLayout=b.newLayout;
    b.newLayout=VK_IMAGE_LAYOUT_PRESENT_SRC_KHR;
    vkCmdPipelineBarrier(cmd,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,0,0,0,0,0,1,&b);
    OK(vkEndCommandBuffer(cmd));
    VkPipelineStageFlags stage=VK_PIPELINE_STAGE_TRANSFER_BIT;
    VkSubmitInfo sub={.sType=VK_STRUCTURE_TYPE_SUBMIT_INFO,.waitSemaphoreCount=1,.pWaitSemaphores=&start,.pWaitDstStageMask=&stage,
        .commandBufferCount=1,.pCommandBuffers=&cmd,.signalSemaphoreCount=1,.pSignalSemaphores=&end};
    mark("submit");
    OK(vkQueueSubmit(q,1,&sub,0));
    mark("submitted");
    VkPresentInfoKHR pres={.sType=VK_STRUCTURE_TYPE_PRESENT_INFO_KHR,.waitSemaphoreCount=1,.pWaitSemaphores=&end,.swapchainCount=1,.pSwapchains=&sc,.pImageIndices=&idx};
    OK(vkQueuePresentKHR(q,&pres));
    mark("present");
}
