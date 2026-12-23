/* Hook the inlet temperature and the uniform energy source to the named zones. */
#include "udf.h"
DEFINE_PROFILE(cabin_k,thread,index)
{
    face_t f;
    real ambient = RP_Get_Real("rv/ambient");
    begin_f_loop(f,thread) { F_PROFILE(f,thread,index) = ambient; } end_f_loop(f,thread)
}
DEFINE_SOURCE(brow_generation,cell,thread,ds,eqn)
{
    ds[eqn] = 0;
    return RP_Get_Real("rv/source");
}
