package app.mediguardian.reminders;

import android.content.*;
import android.database.*;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;
import java.io.*;

/** Only a single read-only, versioned APK is shared with the system installer. */
public final class UpdateFile extends ContentProvider {
    static final String MIME="application/vnd.android.package-archive";
    public boolean onCreate(){return true;}
    public String getType(Uri uri){return MIME;}
    private File resolve(Uri uri){
        String path=uri.getPath();
        if(path==null||!path.matches("/guardian-[0-9]+[.]apk"))throw new SecurityException();
        return new File(getContext().getCacheDir(),path.substring(1));
    }
    public ParcelFileDescriptor openFile(Uri uri,String mode)throws FileNotFoundException{
        if(!"r".equals(mode))throw new SecurityException();
        return ParcelFileDescriptor.open(resolve(uri),ParcelFileDescriptor.MODE_READ_ONLY);
    }
    public Cursor query(Uri uri,String[] columns,String selection,String[] args,String sort){
        File f=resolve(uri);
        if(columns==null)columns=new String[]{OpenableColumns.DISPLAY_NAME,OpenableColumns.SIZE};
        MatrixCursor cursor=new MatrixCursor(columns);
        MatrixCursor.RowBuilder row=cursor.newRow();
        for(String col:columns){
            if(OpenableColumns.DISPLAY_NAME.equals(col))row.add(f.getName());
            else if(OpenableColumns.SIZE.equals(col))row.add(f.length());
            else row.add(null);
        }
        return cursor;
    }
    public Uri insert(Uri u,ContentValues v){throw new UnsupportedOperationException();}
    public int update(Uri u,ContentValues v,String s,String[] a){throw new UnsupportedOperationException();}
    public int delete(Uri u,String s,String[] a){throw new UnsupportedOperationException();}
}
