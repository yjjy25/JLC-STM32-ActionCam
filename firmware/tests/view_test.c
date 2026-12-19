#include "view.h"
#include <stdio.h>
#include <assert.h>
#include <string.h>
extern uint8_t coverage[78][104];

int main(void) {
    static uint8_t data[MAX_JPEG];
    for (unsigned i=0;i<2;i++) {
        FILE *file=fopen(i?"VGA.JPG":"QVGA.JPG","rb");
        assert(file);
        size_t size=fread(data,1,sizeof data,file);
        fclose(file);
        Jpeg frame;
        assert(jpeg_find(data,size,&frame));
        memset(coverage,0,sizeof coverage);
        assert(view_image(&frame));
        for(unsigned y=0;y<78;y++) for(unsigned x=0;x<104;x++) assert(coverage[y][x]==1);
        view_status(i?"PHOTO":"REC",i?3690:3810,i!=0,67,115);
        file=fopen(i?"VGA.bin":"QVGA.bin","wb");
        assert(file && fwrite(view_pixels(),2,160*80,file)==160*80 && !fclose(file));
        frame.size/=2;
        assert(!view_image(&frame));
    }
    view_notice("LOW SYS","CHECK POWER");
    assert(!view_image(NULL));
    puts("PASS thumbnail decoder, QVGA + VGA, truncated inputs rejected");
    return 0;
}
