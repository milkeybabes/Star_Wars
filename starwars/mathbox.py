"""Reference integer arithmetic for the original SWMP rotation kernels.
Used by SpaceTracking for the live camera orientation; world positions and
perspective still use the prototype float coordinate system.
The original UNITV uses $4000 for 1.0. PITCH/YAW/ROLL add half an LSB.
"""
ONE = 0x4000


def s16(n):
    return ((int(n) + 0x8000) & 0xffff) - 0x8000


def mac_q14(terms, rounded=False):
    """Signed multiply/accumulate, Q14 result with optional half-LSB bias.

    Reference for the documented equations, not a microinstruction emulator.
    Does not model intermediate hardware accumulator overflow.
    """
    return s16((sum(s16(a)*s16(b) for a,b in terms) + (0x2000 if rounded else 0)) >> 14)


IDENTITY = ((ONE,0,0),(0,ONE,0),(0,0,ONE))


def rotate(rows, axis, sine, cosine):
    """SWMP PITCH/YAW/ROLL equations, independently applied to each row."""
    # X,Y and Y,Z rotate in the conventional direction. Pitch Z,X likewise.
    i,j = {'yaw': (0,1), 'roll': (1,2), 'pitch': (2,0)}[axis]
    out=[]
    for row in rows:
        a,b=row[i],row[j]
        new=list(row)
        new[i]=mac_q14(((a,cosine),(b,-sine)),True)
        new[j]=mac_q14(((a,sine),(b,cosine)),True)
        out.append(tuple(new))
    return tuple(out)


def rotation_step(residue):
    """WSMAIN RHRSDU: choose one of the original two magic angles."""
    sign = -1 if residue < 0 else 1
    if abs(residue) >= 78:
        return residue-sign*78, sign*0x590, 0x3fc2
    if abs(residue) >= 14:
        return residue-sign*14, sign*0x100, 0x3ffe
    return residue,0,ONE
