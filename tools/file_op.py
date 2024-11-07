import os, sys
import getopt

#TOTEST remove files ends with xxx
def rm_files_with_postfix(dir, postfixes):
    for root, _, files in os.walk(dir):
        for file in files:
            for postfix in postfixes:
                if file.endswith(postfix):
                    # find it. remove it
                    path = os.path.join(root, file)
                    os.remove(path)
                    print("Remove", path)
        

def main(argv):
    # parse params
    op_type = argv[0]
    if op_type == 'rm':# remove files
        USAGE = "python file_op.py rm -d <input_dir> -p postfix1;postfix2"
        try:
            opts, args = getopt.getopt(argv[1:], "hd:p:", ["input_dir=", "postfixes=", ])
            #print(opts, '\n', args)
        except getopt.GetoptError:
            print(USAGE)
            sys.exit(2)
        dir, postfixes = "", []
        for opt, arg in opts:
            if opt == '-h':
                print(USAGE)
                sys.exit()
            elif opt in ("-d", "--input_dir"):
                dir = arg
            elif opt in ('-p', "--postfixes"):
                postfixes = arg.split(';')
        print(f"[RemoveFiles] input_dir={dir} | postfixes={postfixes}")
        rm_files_with_postfix(dir, postfixes)

if __name__ == '__main__':
    '''Use case
    python file_op.py rm -d  "S:\InPolimi\ResearchProjects\CCI_HRLC\Phase2\Processing_and_data_descriptions\Existing_products" -p "tar;zip;tar.gz;rar"
    '''
    main(sys.argv[1:])